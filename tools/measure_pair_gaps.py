"""Measure shaped pair gaps in the reference fonts and their disagreement.

This is TEST-PLAN §0's calibration item *the §c pair-gap disagreement table*.
§c's spacing gates ("mean pair-gap deviation ≤ 0.050 × x_height", "max ≤
0.120") are written against a band, and nothing can argue about them until
that band is measured.

What is measured (TEST-PLAN §c, verbatim): the corpus is shaped with HarfBuzz
at upm scale, **kerning off and kerning on separately**, and for every adjacent
glyph pair in the shaped stream the **pair gap** is

    min over sample rows of
        (origin_right + leftProfile_right[row]) − (origin_left + rightProfile_left[row])

taken over the rows where *both* glyphs carry ink (their vertical overlap),
sampled inside the spacing band ``[-0.02, 1.02] × x-height``
(``genome.spacing.band``, :data:`phene_type.render.profiles.DEFAULT_BAND`), and
normalized by that font's own x-height.

Method notes, and why each choice:

* **Outlines, not rasters.**  Edge profiles come from
  :func:`phene_type.render.profiles.row_extremes`, which intersects each cubic
  with the sample row in closed form.  A hinted rasterization would quantize
  the very quantity the gate is sensitive to (a 0.005 × x-height difference is
  ~5 font units here), and refdata's own FreeType probes report sub-pixel
  deltas for exactly that reason (TEST-PLAN §0).
* **Both outline formats.**  Contours are pulled through
  :mod:`phene_type.evaluate.raster`'s pen, which decomposes components and
  converts glyf quadratics to cubics, so ``glyf`` and ``CFF`` faces go down one
  path.  Where a face's file is a collection the manifest says which sub-family
  to take, and it is selected by family/subfamily name.
* **Keyed by glyph name, not character.**  The shaped stream is what is
  measured, so a ligature or any other substitution is honoured; pairs join
  across fonts on the glyph-name pair.
* **Pairs spanning a space are skipped** — a word gap is a spacing question of
  a different kind (§d's evenness of colour owns it), and the space glyph has
  no ink to profile.

Which faces: the population's **drop-in faces**,
read from the manifest — the group whose files a cloner supplies rather than
fetches.  They are here because they are the faces this tool's published table
was measured on, not because any of them carries a standing: the manifest
decides who is in the group, this file names none of them, and a face added to
or removed from it changes the table by itself.

Calibration pairs (TEST-PLAN §0) are measured, never asserted by name.
Two faces are **one spacing design** when their *advance widths agree for every
pair both of them shape*, normalized by upm; that is a fact about the files and
:func:`spacing_designs` reads it off the measurement already in hand.  A pair of
faces inside one design is a **clone pair**: two sources for *shape*, ONE design
for spacing.  It is reported, labelled, and kept OUT of the band — it is the
method's own control and it should come out near zero.  The **band** is every
*cross-design* pair, combined per glyph pair by taking the **smaller**
(stricter) of them.  On the population as it stands the partition is
unambiguous: within a design every shared pair's advance agrees to 0.0, across
designs every single one differs.

Outputs (both under ``refdata/metrics/``):

* ``pair-gaps.json`` — per font, per kern state, per glyph-name pair: gap in
  x-heights and font units, occurrence count and contexts; then the per-pair
  cross-font disagreements, the band, and the aggregate statistics.
* ``pair-gaps.md`` — the aggregates, the most-disagreeing pairs, a *gate
  sanity* section that holds the measured band up against §c's written gates,
  and the sanity checks this tool refuses to believe its own output without.
* ``debug/pair-gap-<font>-<left><right>.png`` — one shaped pair drawn with
  both edge profiles and the minimising row overlaid, for eyeballing.

This tool reports tension with TEST-PLAN; it never edits it.

Usage::

    python tools/measure_pair_gaps.py [--refs-dir refdata] [--out-dir refdata/metrics]

Faces that are absent (a drop-in face is supplied by the cloner and no font
binary is tracked — ARCHITECTURE §11, refdata/LICENSE-NOTES.md) are skipped and
recorded as missing, so the tool still runs on a partial population; with only
one design present there is no band, and it says so.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
from typing import Sequence

import numpy as np

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:            # running the tool from a checkout
    sys.path.insert(0, str(REPO))
if str(REPO / "src") not in sys.path:    # ...and this checkout's own package,
    sys.path.insert(0, str(REPO / "src"))   # ahead of any installed copy

import uharfbuzz as hb                                        # noqa: E402
from fontTools.pens.boundsPen import BoundsPen                # noqa: E402

from phene_type.evaluate.raster import (                        # noqa: E402
    CubicContour,
    ReferenceFont,
    load_font,
)
# The pen is reached for directly because ``ReferenceFont.contours`` is keyed by
# character and this tool must extract by *glyph name* — the shaped stream may
# hold glyphs no single character maps to.  Nothing under src/phene_type/ is modified.
from phene_type.evaluate.raster import _CubicPen                # noqa: E402
from phene_type.render.profiles import DEFAULT_BAND, row_extremes  # noqa: E402

__all__ = [
    "CORPUS",
    "FontPairGaps",
    "REFERENCES",
    "SAMPLE_ROWS",
    "advance_designs",
    "clone_aggregates",
    "compare_fonts",
    "reference_set",
    "spacing_designs",
    "KERN_PROBE_CORPUS",
    "gate_sanity",
    "main",
    "measure_all",
    "render_debug_pair",
    "run_sanity_checks",
]

#: TEST-PLAN §c's corpus, minus its kern-pair probe list (``refdata`` §6
#: already measures those pairs in isolation; here we want *shaped text*).
#: The control strings are shaped as one line — pairs spanning the spaces are
#: dropped, so this is identical to shaping ``nn``, ``no``, ... separately.
CORPUS: tuple[str, ...] = (
    "hamburgevons",
    "minimum",
    "sphinx of black quartz judge my vow",
    "how vexingly quick daft zebras jump",
    "the five boxing wizards jump quickly",
    "nn no on oo nono anon",
)

#: §c's kern-pair probe list, measured as a clearly-labelled **supplement**
#: to the headline corpus above.  It is separated because the headline numbers
#: must be "the corpus, shaped" and nothing else — but without it the kern-on
#: comparison is nearly vacuous: on this population some of the designs kern
#: no lowercase-lowercase pair in running text at all, which the measured
#: ``kern_coverage`` table says face by face rather than this comment.
KERN_PROBE_CORPUS: tuple[str, ...] = (
    "va", "av", "vo", "ov", "wa", "aw", "ya", "ay", "ta", "to",
    "r.", "r,", "y.", "y,",
    "AV", "AT", "AY", "LT", "PA", "TA", "Ta", "Te", "To", "Tr", "Ty",
    "VA", "Va", "Vo", "WA", "We", "Yo",
)

#: Sample rows across the spacing band.  ARCHITECTURE §10 fixes the *engine's*
#: :data:`~phene_type.render.base.PROFILE_ROWS` at 64; measurement samples finer
#: (a min over more rows can only be more accurate) and the 64-row value is
#: reported alongside as a resolution check.
SAMPLE_ROWS = 128
#: Rows the shipped engine profile uses, measured too so the gate can be shown
#: to be insensitive to the difference.
ENGINE_ROWS = 64

#: Glyphs that end a pair rather than forming one.
SKIP_GLYPHS = frozenset({"space", "uni0020", "nbspace"})

#: The upm-normalized advance agreement below which two faces are held to be
#: one spacing design.  Not a tolerance anybody tuned: real clones agree
#: EXACTLY (the measured maximum inside a design is 0.0 and across designs
#: every shared pair differs, by 0.0006 at the narrowest), so this is only a
#: guard against a float that came back through a division.
DESIGN_EPS = 1e-9


def reference_set(refdata: str | Path = REPO / "refdata"
                  ) -> tuple[dict[str, object], ...]:
    """The faces to measure, read from the manifest — never spelled here.

    The population's **drop-in** entries: the faces a cloner supplies rather
    than fetches (``refdata/LICENSE-NOTES.md``), which is the group this
    tool's published table was measured on.  The table is tracked, so each
    face is keyed and labelled by its neutral manifest ``id`` and never by its
    name (:func:`phene_type.model.population.face_ids`); the manifest is where
    an id is looked up.
    """
    from phene_type.model.population import manifest

    out: list[dict[str, object]] = []
    for _key, entry in sorted(manifest(refdata).items()):
        if not entry.get("drop_in_file"):
            continue
        out.append({
            "slug": str(entry["id"]),
            "file": str(entry["drop_in_file"]),
            "label": str(entry["id"]),
            "family": entry.get("drop_in_family") or None,
            "subfamily": "Regular",
        })
    return tuple(out)


#: Resolved once at import, the way ``measure_wide.KNOWN`` is: a loader of
#: files, whose membership is the manifest's decision and not this tool's.
REFERENCES: tuple[dict[str, object], ...] = reference_set()

#: TEST-PLAN §c's written gates, for the *gate sanity* comparison only.
GATES = {
    "kern_off": {"mean": 0.050, "max": 0.120, "milestone": "M3 (no kern)"},
    "kern_on": {"mean": 0.040, "max": 0.100, "milestone": "M4 (kerned)"},
}
#: §c's aspirational targets, reported not enforced.
TARGETS = {"mean": 0.025, "max": 0.060}

KERN_STATES = ("kern_off", "kern_on")


# --------------------------------------------------------------------------
# edge profiles
# --------------------------------------------------------------------------

def _band_rows(x_height: float, rows: int,
               band: Sequence[float] = DEFAULT_BAND) -> list[float]:
    """Row-centre y coordinates (font units) of the spacing band."""
    low, high = float(band[0]) * x_height, float(band[1]) * x_height
    step = (high - low) / rows
    return [low + (index + 0.5) * step for index in range(rows)]


class GlyphProfiles:
    """One glyph's left/right edge profile over the spacing band.

    ``left[i]`` is ``+inf`` and ``right[i]`` is ``-inf`` on a row the outline
    misses, which is the "no ink" encoding
    :class:`phene_type.render.base.EdgeProfile` uses; a row where either glyph
    reports no ink is outside the pair's vertical overlap and contributes
    nothing to the minimum.
    """

    __slots__ = ("name", "left", "right", "bounds", "advance", "lsb")

    def __init__(self, name: str, contours: Sequence[CubicContour],
                 ys: Sequence[float], bounds, advance: float, lsb: float):
        self.name = name
        extremes = [row_extremes(contours, y) for y in ys]
        self.left = tuple(e[0] for e in extremes)
        self.right = tuple(e[1] for e in extremes)
        self.bounds = bounds
        self.advance = advance
        self.lsb = lsb

    @property
    def ink_width(self) -> float | None:
        return None if self.bounds is None else self.bounds[2] - self.bounds[0]


def _min_gap(left: GlyphProfiles, right: GlyphProfiles,
             delta: float) -> float | None:
    """Minimum ink distance with the right glyph's origin ``delta`` to the right.

    ``None`` when the two glyphs share no row with ink in both — there is no
    vertical overlap, so §c's gap is not defined for the pair.
    """
    best: float | None = None
    for l_right, r_left in zip(left.right, right.left):
        if not (math.isfinite(l_right) and math.isfinite(r_left)):
            continue
        gap = delta + r_left - l_right
        if best is None or gap < best:
            best = gap
    return best


# --------------------------------------------------------------------------
# per-font measurement
# --------------------------------------------------------------------------

class FontPairGaps:
    """Shapes TEST-PLAN §c's corpus for one face and measures every pair gap."""

    def __init__(self, path: Path, slug: str, label: str,
                 family: str | None = None, subfamily: str = "Regular",
                 rows: int = SAMPLE_ROWS, corpus: Sequence[str] = CORPUS):
        self.path = Path(path)
        self.slug = slug
        self.label = label
        self.rows = rows
        self.corpus = tuple(corpus)
        self.font: ReferenceFont = load_font(self.path, family=family,
                                             subfamily=subfamily, label=label)
        self.upem = self.font.upem
        self.x_height = self.font.x_height
        self.glyph_set = self.font.ttfont.getGlyphSet()
        self.glyph_order = self.font.ttfont.getGlyphOrder()
        self.hmtx = self.font.ttfont["hmtx"]
        self._ys = _band_rows(self.x_height, rows)
        self._profiles: dict[str, GlyphProfiles] = {}
        self._hb_font: hb.Font | None = None

    # -- outlines --------------------------------------------------------
    def contours(self, glyph_name: str) -> tuple[CubicContour, ...]:
        pen = _CubicPen(self.glyph_set)
        self.glyph_set[glyph_name].draw(pen)
        return tuple(pen.contours)

    def profiles(self, glyph_name: str) -> GlyphProfiles:
        cached = self._profiles.get(glyph_name)
        if cached is None:
            bounds_pen = BoundsPen(self.glyph_set)
            self.glyph_set[glyph_name].draw(bounds_pen)
            advance, lsb = self.hmtx[glyph_name]
            cached = GlyphProfiles(glyph_name, self.contours(glyph_name),
                                   self._ys, bounds_pen.bounds,
                                   float(advance), float(lsb))
            self._profiles[glyph_name] = cached
        return cached

    # -- shaping ---------------------------------------------------------
    def _hb(self) -> hb.Font:
        if self._hb_font is None:
            blob = hb.Blob.from_file_path(str(self.path))
            face = hb.Face(blob, self.font.face_index)
            font = hb.Font(face)
            font.scale = (self.upem, self.upem)
            self._hb_font = font
        return self._hb_font

    def shape(self, text: str, kern: bool) -> list[dict]:
        """Shaped run at upm scale: glyph name, pen origin, advance, offset."""
        buffer = hb.Buffer()
        buffer.add_str(text)
        buffer.guess_segment_properties()
        hb.shape(self._hb(), buffer, {"kern": kern})
        out: list[dict] = []
        pen = 0.0
        for info, pos in zip(buffer.glyph_infos, buffer.glyph_positions):
            name = (self.glyph_order[info.codepoint]
                    if info.codepoint < len(self.glyph_order)
                    else f"gid{info.codepoint}")
            out.append({
                "glyph": name,
                "cluster": info.cluster,
                "origin": pen + pos.x_offset,
                "x_advance": float(pos.x_advance),
            })
            pen += pos.x_advance
        return out

    # -- the measurement -------------------------------------------------
    def measure(self, corpus: Sequence[str] | None = None,
                structural: bool = True) -> dict:
        """``{kern_state: {"pairs": {...}, ...}}`` plus font-level metrics."""
        corpus = self.corpus if corpus is None else tuple(corpus)
        result: dict[str, object] = {
            # no "file": a face's filename is its name; the manifest holds it
            "label": self.label,
            "face_index": self.font.face_index,
            "upem": self.upem,
            "x_height": self.x_height,
            "sample_rows": self.rows,
            "band_x_heights": list(DEFAULT_BAND),
            "corpus": list(corpus),
        }
        for kern in (False, True):
            state = "kern_on" if kern else "kern_off"
            pairs: dict[str, dict] = {}
            for text in corpus:
                run = self.shape(text, kern=kern)
                for i in range(len(run) - 1):
                    left, right = run[i], run[i + 1]
                    if (left["glyph"] in SKIP_GLYPHS
                            or right["glyph"] in SKIP_GLYPHS):
                        continue
                    lp = self.profiles(left["glyph"])
                    rp = self.profiles(right["glyph"])
                    delta = right["origin"] - left["origin"]
                    gap = _min_gap(lp, rp, delta)
                    key = f"{left['glyph']}|{right['glyph']}"
                    entry = pairs.get(key)
                    context = f"{text}@{left['cluster']}"
                    if entry is None:
                        entry = {
                            "left": left["glyph"],
                            "right": right["glyph"],
                            "gap_units": None if gap is None else round(gap, 3),
                            "gap": (None if gap is None
                                    else round(gap / self.x_height, 5)),
                            "advance_delta_units": round(delta, 3),
                            "count": 0,
                            "contexts": [],
                            "gap_units_min": gap,
                            "gap_units_max": gap,
                            "no_vertical_overlap": gap is None,
                        }
                        pairs[key] = entry
                    entry["count"] += 1
                    if len(entry["contexts"]) < 8:
                        entry["contexts"].append(context)
                    if gap is not None:
                        entry["gap_units_min"] = min(entry["gap_units_min"], gap)
                        entry["gap_units_max"] = max(entry["gap_units_max"], gap)
            # context-invariance: a pair gap depends only on the two outlines
            # and the (kerned) advance, so it must be identical everywhere the
            # pair occurs.  A spread means contextual positioning is in play.
            spread = 0.0
            for entry in pairs.values():
                if entry["gap_units_min"] is None:
                    entry.pop("gap_units_min"), entry.pop("gap_units_max")
                    continue
                spread = max(spread,
                             entry["gap_units_max"] - entry["gap_units_min"])
                entry.pop("gap_units_min")
                entry.pop("gap_units_max")
            values = [e["gap"] for e in pairs.values() if e["gap"] is not None]
            result[state] = {
                "pairs": dict(sorted(pairs.items())),
                "n_pairs": len(pairs),
                "n_measured": len(values),
                "max_context_spread_units": round(spread, 4),
                "min_gap": round(min(values), 5) if values else None,
                "median_gap": round(float(np.median(values)), 5) if values else None,
                "max_gap": round(max(values), 5) if values else None,
                "negative_gaps": sorted(k for k, e in pairs.items()
                                       if e["gap"] is not None and e["gap"] < 0),
            }
        # which pairs this face actually kerns inside this corpus
        off = result["kern_off"]["pairs"]          # type: ignore[index]
        on = result["kern_on"]["pairs"]            # type: ignore[index]
        kerned = {}
        for key, entry in off.items():
            other = on.get(key)
            if other is None or entry["gap_units"] is None \
                    or other["gap_units"] is None:
                continue
            delta = other["gap_units"] - entry["gap_units"]
            if abs(delta) > 0.01:
                kerned[key] = round(delta, 2)
        result["kern_coverage"] = {
            "n_pairs_kerned": len(kerned),
            "n_pairs": len(off),
            "kerned_pairs_units": dict(sorted(kerned.items())),
        }
        if structural:
            result["structural"] = self._structural()
        return result

    def _structural(self) -> dict:
        """TEST-PLAN §c's measured structural bands, as a method cross-check."""
        out: dict[str, object] = {}
        gaps: dict[str, float] = {}
        for left, right in (("n", "n"), ("n", "o"), ("o", "n"), ("o", "o")):
            lp, rp = self.profiles(left), self.profiles(right)
            gap = _min_gap(lp, rp, lp.advance)
            gaps[left + right] = gap
            out[f"{left}{right}_gap"] = round(gap / self.x_height, 5)
            out[f"{left}{right}_gap_units"] = round(gap, 2)
        n = self.profiles("n")
        out["n_advance"] = n.advance
        out["n_ink_width"] = round(n.ink_width, 2)
        # §c sanity: the n-n gap must be the advance minus the ink width, since
        # both stems are vertical and span the band.
        out["nn_gap_from_advance_units"] = round(n.advance - n.ink_width, 2)
        out["nn_gap_residual_units"] = round(
            gaps["nn"] - (n.advance - n.ink_width), 4)
        out["no_over_nn"] = round(gaps["no"] / gaps["nn"], 4)
        out["on_over_nn"] = round(gaps["on"] / gaps["nn"], 4)
        out["oo_over_nn"] = round(gaps["oo"] / gaps["nn"], 4)
        out["no_minus_on"] = round((gaps["no"] - gaps["on"]) / self.x_height, 5)
        # resolution check: the same four gaps at the engine's 64 rows
        coarse_ys = _band_rows(self.x_height, ENGINE_ROWS)
        coarse: dict[str, GlyphProfiles] = {}
        for name in ("n", "o"):
            bounds_pen = BoundsPen(self.glyph_set)
            self.glyph_set[name].draw(bounds_pen)
            advance, lsb = self.hmtx[name]
            coarse[name] = GlyphProfiles(name, self.contours(name), coarse_ys,
                                         bounds_pen.bounds, float(advance),
                                         float(lsb))
        worst = 0.0
        for left, right in (("n", "n"), ("n", "o"), ("o", "n"), ("o", "o")):
            value = _min_gap(coarse[left], coarse[right], coarse[left].advance)
            worst = max(worst, abs(value - gaps[left + right]) / self.x_height)
        out[f"max_delta_vs_{ENGINE_ROWS}_rows"] = round(worst, 6)
        return out


# --------------------------------------------------------------------------
# cross-font comparison
# --------------------------------------------------------------------------

def _stats(values: Sequence[float]) -> dict:
    if not values:
        return {"n": 0, "median": None, "mean": None, "p95": None, "max": None}
    array = np.asarray(values, dtype=float)
    return {
        "n": int(array.size),
        "median": round(float(np.median(array)), 5),
        "mean": round(float(array.mean()), 5),
        "p95": round(float(np.percentile(array, 95)), 5),
        "max": round(float(array.max()), 5),
    }


def advance_designs(advances: dict[str, dict[str, float]]) -> dict[str, object]:
    """Partition faces into SPACING DESIGNS by their advances, and pair them up.

    *advances* is ``{face: {key: advance / upm}}`` — whatever keys the caller
    measures on, as long as they mean the same thing across faces.

    TEST-PLAN §0 wants the disagreement band taken across designs and the
    metric-clone pair held out of it as the method's control.  Which faces are
    one design is **measured**, never asserted by name: two faces
    are one design when their advances agree for *every* key both of them
    have.  A single disagreement is enough to separate them, which is the
    strict direction — an accidental clone pairing would remove a face from
    the band, while an accidental separation only widens it.

    Returns the designs, the cross-design ``band_pairs`` and the within-design
    ``clone_pairs``, each sorted so the answer never depends on dict order.

    This lives here, and ``tools/calibrate_sidebearings.py`` imports it,
    because "which faces are one spacing design" has to be ONE answer:
    two tools measuring it two ways could group the same population
    differently and neither would be wrong.
    """
    slugs = sorted(advances)
    same: dict[str, set[str]] = {s: {s} for s in slugs}
    for i, a in enumerate(slugs):
        for b in slugs[i + 1:]:
            shared = set(advances[a]) & set(advances[b])
            if not shared:          # nothing in common: no claim either way
                continue
            if all(abs(advances[a][k] - advances[b][k]) <= DESIGN_EPS
                   for k in shared):
                same[a].add(b)
                same[b].add(a)
    designs: list[list[str]] = []
    seen: set[str] = set()
    for slug in slugs:              # transitive closure; a design is a clique
        if slug in seen:
            continue
        group = sorted(same[slug])
        seen.update(group)
        designs.append(group)

    band = sorted((a, b) for i, g in enumerate(designs)
                  for h in designs[i + 1:] for a in g for b in h)
    clones = sorted((g[i], g[j]) for g in designs
                    for i in range(len(g)) for j in range(i + 1, len(g)))
    return {"designs": designs, "band_pairs": band, "clone_pairs": clones}


def spacing_designs(per_font: dict[str, dict]) -> dict[str, object]:
    """:func:`advance_designs` over this tool's own measurement.

    ``advance_delta_units`` on the unkerned pass is the left glyph's advance,
    so the partition costs nothing beyond the shaping already done: the numbers
    that decide it are the ones the table is built from.
    """
    advances: dict[str, dict[str, float]] = {}
    for slug, data in per_font.items():
        state = data.get("kern_off")
        upem = float(data.get("upem") or 0.0) or 1.0
        if not state:
            continue
        advances[slug] = {key: float(entry["advance_delta_units"]) / upem
                          for key, entry in state["pairs"].items()
                          if entry.get("advance_delta_units") is not None}
    return advance_designs(advances)


def compare_fonts(per_font: dict[str, dict],
                  designs: dict[str, object] | None = None) -> dict:
    """Per-pair disagreements, the band, and the aggregate statistics.

    *designs* is :func:`spacing_designs`' answer; passing the headline corpus's
    answer to a supplementary corpus keeps the two tables partitioned the same
    way, which is the only way their aggregates can be read side by side.
    """
    designs = spacing_designs(per_font) if designs is None else designs
    band_pairs: list[tuple[str, str]] = [
        (a, b) for a, b in designs["band_pairs"]]        # type: ignore[union-attr]
    clone_pairs: list[tuple[str, str]] = [
        (a, b) for a, b in designs["clone_pairs"]]       # type: ignore[union-attr]

    out: dict[str, object] = {}
    for state in KERN_STATES:
        gaps: dict[str, dict[str, float]] = {}
        for slug, data in per_font.items():
            if state not in data:
                continue
            for key, entry in data[state]["pairs"].items():
                if entry["gap"] is None:
                    continue
                gaps.setdefault(key, {})[slug] = entry["gap"]

        rows: dict[str, dict] = {}
        for key, by_font in sorted(gaps.items()):
            row: dict[str, object] = {"gaps": dict(sorted(by_font.items()))}
            for a, b in band_pairs:
                if a in by_font and b in by_font:
                    row[f"{a}_vs_{b}"] = round(abs(by_font[a] - by_font[b]), 5)
            for a, b in clone_pairs:
                if a in by_font and b in by_font:
                    row[f"clone_pair_{a}_vs_{b}"] = round(
                        abs(by_font[a] - by_font[b]), 5)
            band = [row[f"{a}_vs_{b}"] for a, b in band_pairs
                    if f"{a}_vs_{b}" in row]
            # TEST-PLAN §0: combine by taking the smallest, the stricter bound.
            # A pair not every band pair can see (one face may shape `fi` as a
            # ligature, so the `f|i` pair exists only in the others) has no
            # "smaller of them" to take: it is recorded, flagged, and kept out
            # of the band aggregates rather than being silently treated as if
            # every design had voted.
            row["band_sources"] = len(band)
            row["band"] = min(band) if len(band) == len(band_pairs) else None
            if 0 < len(band) < len(band_pairs):
                row["band_single_source"] = band[0]
            rows[key] = row

        aggregates: dict[str, dict] = {}
        for a, b in band_pairs:
            name = f"{a}_vs_{b}"
            values = [r[name] for r in rows.values() if name in r]
            aggregates[name] = _stats(values)
            aggregates[name]["role"] = "calibration pair (band member)"
        for a, b in clone_pairs:
            name = f"clone_pair_{a}_vs_{b}"
            clone = [r[name] for r in rows.values() if name in r]
            aggregates[name] = _stats(clone)
            aggregates[name]["role"] = (
                "metric-clone control — NOT part of the band (TEST-PLAN §0)")
        band_values = [r["band"] for r in rows.values() if r["band"] is not None]
        aggregates["band"] = _stats(band_values)
        aggregates["band"]["role"] = (
            "per-pair min("
            + ", ".join(f"{a}_vs_{b}" for a, b in band_pairs)
            + ") over pairs every calibration pair sees — the stricter bound "
              "(TEST-PLAN §0)")
        ranked = sorted((k for k, r in rows.items() if r["band"] is not None),
                        key=lambda k: rows[k]["band"], reverse=True)
        out[state] = {
            "pairs": rows,
            "aggregates": aggregates,
            "most_disagreeing": ranked[:25],
            "single_source_pairs": sorted(
                k for k, r in rows.items() if r["band_sources"] == 1),
            "unshared_pairs": sorted(
                k for k, r in rows.items() if r["band_sources"] == 0),
        }
    return out


def clone_aggregates(aggregates: dict) -> list[tuple[str, dict]]:
    """``[(name, stats)]`` for every metric-clone control in a comparison.

    The controls are found by their key rather than by a face name, because
    which faces are one spacing design is :func:`spacing_designs`' answer and
    may be none of them (then the list is empty and there is no control).
    """
    return [(name, stats) for name, stats in sorted(aggregates.items())
            if name.startswith("clone_pair_")]


def _worst_clone(aggregates: dict) -> dict:
    """The clone control to report: the **loosest** one, when there are several.

    A control that has to come out near zero is only as good as its worst
    member, so a second design with a wider internal spread must not be hidden
    behind a tighter one.
    """
    found = [stats for _name, stats in clone_aggregates(aggregates)
             if stats.get("n")]
    if not found:
        return {"n": 0, "mean": None, "median": None, "p95": None, "max": None}
    return max(found, key=lambda s: (s.get("max") or 0.0))


def gate_sanity(comparison: dict) -> dict:
    """Hold the measured band up against TEST-PLAN §c's written gates."""
    out: dict[str, dict] = {}
    for state in KERN_STATES:
        if state not in comparison:
            continue
        band = comparison[state]["aggregates"]["band"]
        clone = _worst_clone(comparison[state]["aggregates"])
        gate = GATES[state]
        entry = {
            "milestone": gate["milestone"],
            "gate_mean": gate["mean"],
            "gate_max": gate["max"],
            "target_mean": TARGETS["mean"],
            "target_max": TARGETS["max"],
            "band_mean": band["mean"],
            "band_max": band["max"],
            "band_p95": band["p95"],
            "clone_mean": clone["mean"],
            "clone_max": clone["max"],
        }
        if band["mean"] is not None:
            entry["mean_headroom"] = round(gate["mean"] - band["mean"], 5)
            entry["mean_gate_inside_band"] = gate["mean"] < band["mean"]
            entry["mean_ratio_gate_over_band"] = round(
                gate["mean"] / band["mean"], 3) if band["mean"] else None
        if band["max"] is not None:
            entry["max_headroom"] = round(gate["max"] - band["max"], 5)
            entry["max_gate_inside_band"] = gate["max"] < band["max"]
            entry["max_ratio_gate_over_band"] = round(
                gate["max"] / band["max"], 3) if band["max"] else None
        out[state] = entry
    return out


# --------------------------------------------------------------------------
# sanity checks
# --------------------------------------------------------------------------

def run_sanity_checks(per_font: dict[str, dict], comparison: dict) -> dict:
    """The checks this tool refuses to believe its own output without."""
    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "pass": bool(ok), "detail": detail})

    for slug, data in per_font.items():
        st = data["structural"]
        add(f"{slug}: nn gap == n advance − n ink width",
            abs(st["nn_gap_residual_units"]) < 0.5,
            f"measured {st['nn_gap_units']} units vs "
            f"{st['nn_gap_from_advance_units']} expected "
            f"(residual {st['nn_gap_residual_units']} units)")
        add(f"{slug}: no vs on differ plausibly",
            abs(st["no_minus_on"]) < 0.05,
            f"no {st['no_gap']} vs on {st['on_gap']} x-heights "
            f"(delta {st['no_minus_on']})")
        add(f"{slug}: profile resolution stable at {ENGINE_ROWS} rows",
            st[f"max_delta_vs_{ENGINE_ROWS}_rows"] < 0.005,
            f"max n/o gap shift {st[f'max_delta_vs_{ENGINE_ROWS}_rows']} x-heights")
        for state in KERN_STATES:
            negatives = data[state]["negative_gaps"]
            add(f"{slug}/{state}: no negative pair gap (no collision)",
                not negatives,
                "none" if not negatives else f"{len(negatives)}: {negatives[:6]}")
            add(f"{slug}/{state}: pair gap invariant across contexts",
                data[state]["max_context_spread_units"] < 0.5,
                f"max spread {data[state]['max_context_spread_units']} units")

    for state in KERN_STATES:
        if state not in comparison:
            continue
        band = comparison[state]["aggregates"]["band"]
        for name, clone in clone_aggregates(comparison[state]["aggregates"]):
            if not clone["n"]:
                continue
            pair = name[len("clone_pair_"):].replace("_vs_", "↔")
            add(f"{state}: clone pair {pair} disagreement is tiny",
                clone["median"] is not None and clone["median"] < 0.02,
                f"median {clone['median']}, mean {clone['mean']}, "
                f"max {clone['max']} x-heights")
            add(f"{state}: clone pair {pair} well inside the cross-design band",
                band["median"] is not None
                and clone["median"] < band["median"],
                f"clone median {clone['median']} vs band median {band['median']}")

    return {
        "checks": checks,
        "all_pass": all(c["pass"] for c in checks),
        "n_failed": sum(0 if c["pass"] else 1 for c in checks),
    }


# --------------------------------------------------------------------------
# what the tracked table may carry
# --------------------------------------------------------------------------

def withhold(result: dict, hidden) -> dict:
    """*result* as the tracked table may carry it (2026-12-09).

    ``docs/BOUNDARIES.md`` §3: a measure-only face (*hidden*, by id) gets no
    value, row, column, key, label or path of its own, and enters only
    statistics that draw on two or more measure-only faces.  Every entry is
    sorted by how many hidden faces it draws on:

    * none -- kept as measured;
    * exactly one (its block in ``fonts``, its column of gaps, its
      ``<face>_vs_<face>`` comparison and that comparison's aggregates, its
      sanity checks, a band value read from its pair alone) -- dropped; a
      sanity check is folded into one line per check, which passes only if
      every hidden face passed it;
    * two or more (the clone control between two hidden faces, the band,
      which is the smaller of the cross-design pairs) -- kept, with each
      hidden id written as ``measure-only``.

    The band and the gate sanity are computed from the full measurement;
    only what is written changes.
    """
    from phene_type.fonts import MEASURE_ONLY

    hidden = set(hidden)
    measured = list(result.pop("_measured", []))
    band_all = list(result.pop("_band_pairs_all", result["band_pairs"]))
    if not hidden:
        return result

    def count(text: str) -> int:
        return sum(1 for h in hidden if h in text)

    def relabel(text: str) -> str:
        for h in sorted(hidden, key=len, reverse=True):
            text = text.replace(h, MEASURE_ONLY)
        return text

    def fonts(block: dict) -> dict:
        return {k: v for k, v in block.items() if k not in hidden}

    def comparison(block: dict) -> dict:
        out: dict = {}
        for state, entry in block.items():
            rows: dict = {}
            for key, row in entry["pairs"].items():
                sources = [k for k in row if "_vs_" in k
                           and not k.startswith("clone_pair_")]
                new: dict = {}
                for name, value in row.items():
                    if name == "gaps":
                        new["gaps"] = fonts(value)
                    elif name == "band_single_source":
                        if not any(count(k) == 1 for k in sources):
                            new[name] = value
                    elif "_vs_" in name:
                        n = count(name)
                        if n == 0:
                            new[name] = value
                        elif n >= 2:
                            new[relabel(name)] = value
                    else:
                        new[name] = value
                rows[key] = new
            aggregates: dict = {}
            for name, stats in entry["aggregates"].items():
                n = count(name)
                if n == 1:
                    continue
                stats = dict(stats)
                if "role" in stats:
                    stats["role"] = relabel(str(stats["role"]))
                aggregates[relabel(name) if n else name] = stats
            out[state] = {**entry, "pairs": rows, "aggregates": aggregates}
        return out

    result = dict(result)
    result["fonts"] = fonts(result["fonts"])
    result["spacing_designs"] = [[relabel(s) for s in group]
                                 for group in result["spacing_designs"]]
    result["band_pairs"] = [n for n in band_all if not count(n)]
    result["band_pairs_withheld"] = sum(1 for n in band_all if count(n))
    result["clone_pairs"] = [relabel(n) for n in result["clone_pairs"]
                             if count(n) != 1]
    result["comparison"] = comparison(result["comparison"])
    supplement = result.get("kern_probe_supplement")
    if supplement:
        result["kern_probe_supplement"] = {
            **supplement, "fonts": fonts(supplement["fonts"]),
            "comparison": comparison(supplement["comparison"])}

    checks: list = []
    folded: dict = {}
    for check in result["sanity"]["checks"]:
        n = count(check["check"])
        if n == 0:
            checks.append(check)
        elif n >= 2:
            checks.append({**check, "check": relabel(check["check"])})
        else:
            name = relabel(check["check"])
            if name not in folded:
                folded[name] = {"check": name, "pass": True, "n": 0}
                checks.append(folded[name])
            folded[name]["pass"] = folded[name]["pass"] and bool(check["pass"])
            folded[name]["n"] += 1
    for entry in folded.values():
        entry["detail"] = (f"{entry.pop('n')} measure-only faces; their "
                           "readings are withheld")
    result["sanity"] = {
        "checks": checks,
        "all_pass": all(c["pass"] for c in checks),
        "n_failed": sum(0 if c["pass"] else 1 for c in checks),
    }
    result["withheld"] = len(hidden & set(measured))
    return result


# --------------------------------------------------------------------------
# debug render
# --------------------------------------------------------------------------

def render_debug_pair(measurer: FontPairGaps, text: str, kern: bool,
                      out_path: Path, index: int = 0) -> dict:
    """Draw one shaped pair with both edge profiles and the minimising row.

    Outlines are drawn as polylines (not filled) so counters stay visible; the
    left glyph's right profile and the right glyph's left profile are drawn as
    dotted columns, and the row that realises the minimum is the red segment.
    """
    from PIL import Image, ImageDraw           # local: only the debug path

    run = measurer.shape(text, kern=kern)
    left_run, right_run = run[index], run[index + 1]
    lp = measurer.profiles(left_run["glyph"])
    rp = measurer.profiles(right_run["glyph"])
    delta = right_run["origin"] - left_run["origin"]
    ys = measurer._ys

    best_row, best_gap = None, None
    for i, (l_right, r_left) in enumerate(zip(lp.right, rp.left)):
        if not (math.isfinite(l_right) and math.isfinite(r_left)):
            continue
        gap = delta + r_left - l_right
        if best_gap is None or gap < best_gap:
            best_gap, best_row = gap, i

    xh = measurer.x_height
    scale = 220.0 / xh
    pad = 60
    x_min = min(lp.bounds[0], delta + rp.bounds[0]) - 40
    x_max = max(lp.bounds[2], delta + rp.bounds[2]) + 40
    y_min = min(lp.bounds[1], rp.bounds[1], ys[0]) - 40
    y_max = max(lp.bounds[3], rp.bounds[3], ys[-1]) + 40
    width = max(int((x_max - x_min) * scale) + 2 * pad, 620)
    height = int((y_max - y_min) * scale) + 2 * pad

    def px(x: float, y: float) -> tuple[float, float]:
        return (pad + (x - x_min) * scale, height - pad - (y - y_min) * scale)

    image = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(image)

    # band and baseline / x-height guides
    for y, colour in ((0.0, (200, 200, 200)), (xh, (200, 200, 200)),
                      (DEFAULT_BAND[0] * xh, (230, 210, 160)),
                      (DEFAULT_BAND[1] * xh, (230, 210, 160))):
        draw.line([px(x_min, y), px(x_max, y)], fill=colour, width=1)

    def outline(profiles: GlyphProfiles, dx: float, colour) -> None:
        for contour in measurer.contours(profiles.name):
            points: list[tuple[float, float]] = []
            for p0, c1, c2, p3 in contour:
                for step in range(9):
                    t = step / 8.0
                    s = 1.0 - t
                    x = (s ** 3 * p0[0] + 3 * s * s * t * c1[0]
                         + 3 * s * t * t * c2[0] + t ** 3 * p3[0])
                    y = (s ** 3 * p0[1] + 3 * s * s * t * c1[1]
                         + 3 * s * t * t * c2[1] + t ** 3 * p3[1])
                    points.append(px(x + dx, y))
            if len(points) > 1:
                draw.line(points + [points[0]], fill=colour, width=2)

    outline(lp, 0.0, (60, 60, 60))
    outline(rp, delta, (60, 60, 60))

    for i, y in enumerate(ys):
        if math.isfinite(lp.right[i]):
            x, yy = px(lp.right[i], y)
            draw.ellipse([x - 2, yy - 2, x + 2, yy + 2], fill=(20, 90, 200))
        if math.isfinite(rp.left[i]):
            x, yy = px(delta + rp.left[i], y)
            draw.ellipse([x - 2, yy - 2, x + 2, yy + 2], fill=(220, 120, 0))

    if best_row is not None:
        y = ys[best_row]
        draw.line([px(lp.right[best_row], y),
                   px(delta + rp.left[best_row], y)],
                  fill=(215, 20, 40), width=3)
        draw.text((10, 8),
                  f"{measurer.label}   {lp.name}|{rp.name}   "
                  f"kern={'on' if kern else 'off'}   "
                  f"gap = {best_gap:.1f} units = {best_gap / xh:.4f} xh   "
                  f"at row {best_row} of {len(ys)}",
                  fill=(20, 20, 20))
        draw.text((10, 22),
                  "blue = left glyph's right edge profile, orange = right "
                  "glyph's left edge profile, red = the minimising row; "
                  "tan lines = spacing band",
                  fill=(90, 90, 90))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path)
    try:                                   # repo-relative: the .md is tracked
        shown = out_path.resolve().relative_to(REPO)
    except ValueError:
        shown = out_path
    return {"path": str(shown), "pair": f"{lp.name}|{rp.name}",
            "gap_units": None if best_gap is None else round(best_gap, 3),
            "gap": None if best_gap is None else round(best_gap / xh, 5),
            "row": best_row, "rows": len(ys)}


# --------------------------------------------------------------------------
# reporting
# --------------------------------------------------------------------------

def _fmt(value, digits: int = 4) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _markdown(result: dict) -> str:
    per_font = result["fonts"]
    comparison = result["comparison"]
    gates = result["gate_sanity"]
    sanity = result["sanity"]
    lines: list[str] = []
    add = lines.append

    add("# Reference pair-gap disagreement (TEST-PLAN §c)")
    add("")
    add(f"Generated by `tools/measure_pair_gaps.py` — the calibration item "
        f"TEST-PLAN §0 lists as *\"the §c pair-gap disagreement table\"*.")
    add("")
    add(f"- Corpus: {', '.join(repr(t) for t in CORPUS)}")
    add(f"- Spacing band {DEFAULT_BAND[0]}–{DEFAULT_BAND[1]} × x-height, "
        f"{result['sample_rows']} sample rows, exact cubic/row intersection "
        f"(`phene_type.render.profiles.row_extremes`) — no rasterization.")
    add("- Gaps normalized by each font's own x-height. Pairs spanning a "
        "space are skipped.")
    band_names = [n.replace("_vs_", "↔") for n in result.get("band_pairs", [])]
    clone_names = [n.replace("_vs_", "↔")
                   for n in result.get("clone_pairs", [])]
    withheld_pairs = result.get("band_pairs_withheld") or 0
    if withheld_pairs:
        band_names.append(f"{withheld_pairs} cross-design pair"
                          f"{'' if withheld_pairs == 1 else 's'} with a "
                          f"measure-only face")
    add(f"- Band = per-pair **min**({', '.join(band_names) or '—'}), the "
        f"stricter bound (TEST-PLAN §0). "
        + (f"{', '.join(clone_names)} "
           f"{'is' if len(clone_names) == 1 else 'are'} the metric-clone "
           f"control and **not** part of the band."
           if clone_names else
           "No two faces measured here are one spacing design, so there is "
           "no clone control this run."))
    add("- Which faces are one spacing design is **measured**, not asserted: "
        "two faces are one design when their advance widths agree for every "
        "pair both shape. Designs this run: "
        + "; ".join(" + ".join(g)
                    for g in result.get("spacing_designs", [])) + ".")
    add("")
    add("This file reports tension with TEST-PLAN; it does not edit it.")
    add("")

    add("## 1. Fonts measured")
    add("")
    add("| font | upem | x-height (units) | pairs (kern off / on) |")
    add("|---|---|---|---|")
    for slug, data in per_font.items():
        add(f"| {data['label']} | {data['upem']} | "
            f"{_fmt(data['x_height'], 1)} | "
            f"{data['kern_off']['n_pairs']} / {data['kern_on']['n_pairs']} |")
    if result.get("withheld"):
        add(f"| {result['withheld']} measure-only faces | withheld | withheld "
            f"| withheld |")
    add("")
    if result.get("withheld"):
        add("A measure-only face (`docs/BOUNDARIES.md` §3) is measured and "
            "enters the band and the clone control, which draw on two or more "
            "of them; its own readings are not written here.")
        add("")

    add("## 2. Structural anchors (method cross-check vs TEST-PLAN §c)")
    add("")
    add("§c names measured bands for these; reproducing them from the profile "
        "code is the first proof the gap definition is implemented right.")
    add("")
    add("| font | n-n gap (xh) | n-o/n-n | o-n/n-n | o-o/n-n | n-n residual "
        "vs advance−ink (units) |")
    add("|---|---|---|---|---|---|")
    for slug, data in per_font.items():
        st = data["structural"]
        add(f"| {slug} | {_fmt(st['nn_gap'])} | {_fmt(st['no_over_nn'])} | "
            f"{_fmt(st['on_over_nn'])} | {_fmt(st['oo_over_nn'])} | "
            f"{_fmt(st['nn_gap_residual_units'])} |")
    add("")
    add("TEST-PLAN §c's written bands, for comparison: n-n ink gap ∈ "
        "[0.24, 0.30] × xh; n-o/n-n ∈ [0.70, 0.85]; o-o/n-n ∈ [0.50, 0.68].")
    add("")

    add("## 3. Aggregate disagreement")
    add("")
    for state in KERN_STATES:
        if state not in comparison:
            continue
        add(f"### {state.replace('_', ' ')}")
        add("")
        add("| comparison | pairs | median | mean | p95 | max | role |")
        add("|---|---|---|---|---|---|---|")
        for name, stats in comparison[state]["aggregates"].items():
            label = name.replace("_vs_", " ↔ ").replace("clone_pair_", "")
            add(f"| {label} | {stats['n']} | {_fmt(stats['median'])} | "
                f"{_fmt(stats['mean'])} | {_fmt(stats['p95'])} | "
                f"{_fmt(stats['max'])} | {stats.get('role', '')} |")
        add("")
    add("All figures are absolute pair-gap differences in x-heights.")
    add("")
    for state in KERN_STATES:
        single = comparison.get(state, {}).get("single_source_pairs") or []
        if single:
            add(f"- {state.replace('_', ' ')}: "
                + ", ".join(f"`{k}`" for k in single)
                + " are not seen by every calibration pair (a face that shapes "
                  "`fi` as a ligature never produces the `f|i` pair), so they "
                  "carry no \"smaller of them\" and are excluded from the band "
                  "aggregates; their one-sided value is in the JSON as "
                  "`band_single_source`.")
    add("")

    add("### Kern coverage inside the corpus")
    add("")
    add("How much work the `kern` feature actually does here — this is why "
        "the kern-on numbers move so little for some of these designs.")
    add("")
    add("| font | pairs kerned / total | pairs |")
    add("|---|---|---|")
    for slug, data in per_font.items():
        cov = data["kern_coverage"]
        listed = ", ".join(f"`{k}` {v:+.0f}u" for k, v in
                           list(cov["kerned_pairs_units"].items())[:14])
        add(f"| {slug} | {cov['n_pairs_kerned']} / {cov['n_pairs']} | "
            f"{listed or '— none —'} |")
    add("")
    # Read off the coverage table rather than asserted: which faces kern
    # nothing here is the population's business and it changes when the
    # manifest's drop-in group does.
    silent = [s for s, d in per_font.items()
              if not d["kern_coverage"]["n_pairs_kerned"]]
    kerning = {s: d["kern_coverage"]["n_pairs_kerned"]
               for s, d in per_font.items()
               if d["kern_coverage"]["n_pairs_kerned"]}
    if silent and kerning:
        add(f"**{', '.join(silent)} kern no pair in this corpus at all; "
            + ", ".join(f"{s} kerns {n}" for s, n in kerning.items())
            + ".** The \"kerned\" comparison is therefore mostly a "
              "comparison between a design that kerns running text and one "
              "that does not, which is a design disagreement rather than a "
              "measurement artefact. Section 5 measures §c's explicit "
              "kern-probe list, where every face does kern.")
    add("")

    add("## 4. Most-disagreeing pairs")
    add("")
    for state in KERN_STATES:
        if state not in comparison:
            continue
        add(f"### {state.replace('_', ' ')} — top 15 by band")
        add("")
        # Columns come from what was measured and how the designs partitioned:
        # one per face, then one per band pair, the band, then the controls.
        slugs = list(per_font)
        band_keys = list(result.get("band_pairs", []))
        clone_keys = ["clone_pair_" + n for n in result.get("clone_pairs", [])]
        header = "| pair |" + "".join(f" {s} |" for s in slugs)
        header += "".join(f" {n.replace('_vs_', '↔')} |" for n in band_keys)
        header += " **band** |"
        header += "".join(f" clone {n.replace('_vs_', '↔')} |"
                          for n in result.get("clone_pairs", []))
        add(header)
        add("|" + "---|" * (header.count("|") - 1))
        for key in comparison[state]["most_disagreeing"][:15]:
            row = comparison[state]["pairs"][key]
            cells = f"| `{key}` |"
            cells += "".join(f" {_fmt(row['gaps'].get(s))} |" for s in slugs)
            cells += "".join(f" {_fmt(row.get(n))} |" for n in band_keys)
            cells += f" **{_fmt(row.get('band'))}** |"
            cells += "".join(f" {_fmt(row.get(n))} |" for n in clone_keys)
            add(cells)
        add("")

    supplement = result.get("kern_probe_supplement")
    if supplement:
        add("## 5. Kern-pair probe supplement (TEST-PLAN §c's probe list)")
        add("")
        add(supplement["note"])
        add("")
        add(f"Corpus: {', '.join('`' + t + '`' for t in supplement['corpus'])}")
        add("")
        for state in KERN_STATES:
            aggregates = supplement["comparison"][state]["aggregates"]
            add(f"### {state.replace('_', ' ')}")
            add("")
            add("| comparison | pairs | median | mean | p95 | max |")
            add("|---|---|---|---|---|---|")
            for name, stats in aggregates.items():
                label = name.replace("_vs_", " \u2194 ").replace("clone_pair_", "")
                add(f"| {label} | {stats['n']} | {_fmt(stats['median'])} | "
                    f"{_fmt(stats['mean'])} | {_fmt(stats['p95'])} | "
                    f"{_fmt(stats['max'])} |")
            add("")
        add("| font | pairs kerned / total |")
        add("|---|---|")
        for slug, data in supplement["fonts"].items():
            cov = data["kern_coverage"]
            add(f"| {slug} | {cov['n_pairs_kerned']} / {cov['n_pairs']} |")
        add("")

    add("## 6. Gate sanity — measured band vs TEST-PLAN §c's written gates")
    add("")
    add("§c gates a build's *deviation from the best reference class*, which "
        "is not the same quantity as the inter-reference disagreement measured "
        "here; the band is what the bounded-correction rule (TEST-PLAN §0) "
        "would permit as a ceiling if a gate ever had to be relaxed. Reported "
        "for tension only — no threshold is changed here.")
    add("")
    add("| kern state | gate (mean / max) | band (mean / max) | target "
        "(mean / max) | mean headroom | max headroom |")
    add("|---|---|---|---|---|---|")
    for state, entry in gates.items():
        add(f"| {state.replace('_', ' ')} ({entry['milestone']}) | "
            f"{_fmt(entry['gate_mean'], 3)} / {_fmt(entry['gate_max'], 3)} | "
            f"{_fmt(entry['band_mean'])} / {_fmt(entry['band_max'])} | "
            f"{_fmt(entry['target_mean'], 3)} / {_fmt(entry['target_max'], 3)} | "
            f"{_fmt(entry.get('mean_headroom'))} | "
            f"{_fmt(entry.get('max_headroom'))} |")
    add("")
    for state, entry in gates.items():
        pieces = []
        if entry.get("mean_gate_inside_band"):
            pieces.append(
                f"the **mean** gate ({entry['gate_mean']}) is *stricter* than "
                f"the measured band mean ({entry['band_mean']})")
        if entry.get("max_gate_inside_band"):
            pieces.append(
                f"the **max** gate ({entry['gate_max']}) is *stricter* than "
                f"the measured band max ({entry['band_max']})")
        label = state.replace("_", " ")
        if pieces:
            add(f"- **{label}: tension.** " + "; ".join(pieces)
                + ". A build sitting anywhere inside the spread the two "
                  "reference designs themselves occupy could fail this gate; "
                  "the bounded-correction rule caps any relaxation at the band "
                  "value quoted above.")
        else:
            add(f"- **{label}: no tension.** The written gate is looser than "
                f"the disagreement the two reference designs show "
                f"(mean {entry['band_mean']}, max {entry['band_max']}), so the "
                f"gate is achievable by a build that matches either design "
                f"about as well as they match each other.")
    add("")
    for state, entry in gates.items():
        label = state.replace("_", " ")
        pieces = []
        if entry["band_mean"] is not None \
                and TARGETS["mean"] < entry["band_mean"]:
            pieces.append(f"mean target {TARGETS['mean']} < band mean "
                          f"{entry['band_mean']}")
        if entry["band_max"] is not None \
                and TARGETS["max"] < entry["band_max"]:
            pieces.append(f"max target {TARGETS['max']} < band max "
                          f"{entry['band_max']}")
        if pieces:
            add(f"- **{label}: the aspirational *targets* sit inside the "
                f"band** (" + "; ".join(pieces) + "). Reaching them would mean "
                "matching one reference more closely than the two reference "
                "designs match each other — possible, since a build may track "
                "one design, but it is not a neutral \"good typography\" "
                "threshold and should not be read as one.")
    add("")
    probe_gates = result.get("gate_sanity_kern_probe") or {}
    if probe_gates:
        add("### Same comparison on §c's kern-pair probe list (section 5)")
        add("")
        add("| kern state | gate (mean / max) | band (mean / max) | "
            "mean headroom | max headroom |")
        add("|---|---|---|---|---|")
        for state, entry in probe_gates.items():
            add(f"| {state.replace('_', ' ')} | "
                f"{_fmt(entry['gate_mean'], 3)} / {_fmt(entry['gate_max'], 3)} | "
                f"{_fmt(entry['band_mean'])} / {_fmt(entry['band_max'])} | "
                f"{_fmt(entry.get('mean_headroom'))} | "
                f"{_fmt(entry.get('max_headroom'))} |")
        add("")
        for state, entry in probe_gates.items():
            label = state.replace("_", " ")
            pieces = []
            if entry.get("mean_gate_inside_band"):
                pieces.append(f"mean gate {entry['gate_mean']} < band mean "
                              f"{entry['band_mean']}")
            if entry.get("max_gate_inside_band"):
                pieces.append(f"max gate {entry['gate_max']} < band max "
                              f"{entry['band_max']}")
            if pieces:
                add(f"- **{label}: TENSION on the kern-pair probe list.** "
                    + "; ".join(pieces) + ". On the very pairs §c nominates "
                    "for the kerned comparison, the two reference designs "
                    "disagree by more than the gate allows a build to "
                    "deviate. This is where the kerned spacing gate is most "
                    "likely to bind, and where the bounded-correction rule "
                    "would have to be invoked.")
        add("")

    if clone_names:
        add("The clone pair is the more useful positive control: "
            + f"{', '.join(clone_names)} measured out as one spacing design, "
            "and the disagreement between its members (mean "
            + " / ".join(f"{_fmt(gates[s]['clone_mean'])} {s.replace('_', ' ')}"
                         for s in gates)
            + ") is what \"the same spacing, drawn twice\" costs. That is the "
              "floor a matched build should be judged against, not the "
              "cross-design band.")
        add("")

    add("## 7. Sanity checks")
    add("")
    add(f"All pass: **{'yes' if sanity['all_pass'] else 'NO'}** "
        f"({sanity['n_failed']} failed of {len(sanity['checks'])}).")
    add("")
    add("| check | result | detail |")
    add("|---|---|---|")
    for check in sanity["checks"]:
        add(f"| {check['check']} | {'pass' if check['pass'] else '**FAIL**'} | "
            f"{check['detail']} |")
    add("")

    if result.get("debug_renders"):
        add("## 8. Debug renders")
        add("")
        for entry in result["debug_renders"]:
            add(f"- `{entry['path']}` — {entry['pair']}, gap "
                f"{_fmt(entry['gap'])} x-heights at row {entry['row']} of "
                f"{entry['rows']}.")
        add("")

    add("## 9. Missing fonts")
    add("")
    if result["missing"]:
        add("Not measured (measure-only, gitignored — ARCHITECTURE §11): "
            + ", ".join(f"`{m}`" for m in result["missing"]) + ".")
    else:
        add("None — all three references were present.")
    add("")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# driver
# --------------------------------------------------------------------------

def measure_all(refs_dir: str | Path = REPO / "refdata",
                out_dir: str | Path = REPO / "refdata" / "metrics",
                rows: int = SAMPLE_ROWS, corpus: Sequence[str] = CORPUS,
                debug: bool = True, write: bool = True) -> dict:
    """Measure every reference, compare them, and (optionally) write outputs."""
    refs_dir = Path(refs_dir)
    out_dir = Path(out_dir)
    per_font: dict[str, dict] = {}
    measurers: dict[str, FontPairGaps] = {}
    missing: list[str] = []
    for ref in REFERENCES:
        path = refs_dir / str(ref["file"])
        if not path.exists():
            print(f"! missing {path}", file=sys.stderr)
            missing.append(str(ref["slug"]))
            continue
        print(f"measuring {ref['label']} ...", flush=True)
        measurer = FontPairGaps(path, str(ref["slug"]), str(ref["label"]),
                                family=ref["family"],       # type: ignore[arg-type]
                                subfamily=str(ref["subfamily"]),
                                rows=rows, corpus=corpus)
        measurers[str(ref["slug"])] = measurer
        per_font[str(ref["slug"])] = measurer.measure()

    # Which faces are one spacing design, measured once on the headline corpus
    # and carried into the supplement so the two tables partition the same way.
    designs = spacing_designs(per_font)
    comparison = compare_fonts(per_font, designs)

    # §c's kern-pair probe list, measured with the same machinery and kept
    # strictly out of the headline numbers.
    probe_fonts = {slug: m.measure(KERN_PROBE_CORPUS, structural=False)
                   for slug, m in measurers.items()}
    supplement = {
        "note": ("TEST-PLAN §c's kern-pair probe list, measured separately "
                 "from the headline corpus. Reported because some of these "
                 "designs kern no lowercase-lowercase pair in the running "
                 "text, which leaves the kern-on comparison there almost "
                 "unchanged from kern-off."),
        "corpus": list(KERN_PROBE_CORPUS),
        "fonts": probe_fonts,
        "comparison": compare_fonts(probe_fonts, designs),
    }

    result: dict[str, object] = {
        "tool": "tools/measure_pair_gaps.py",
        "spec": "TEST-PLAN §c pair gap; calibration pairs per TEST-PLAN §0",
        "sample_rows": rows,
        "engine_rows": ENGINE_ROWS,
        "band_x_heights": list(DEFAULT_BAND),
        "corpus": list(corpus),
        # Plural, because how many clone pairs there are is the
        # measurement's answer and not an assumption: a population with no two
        # faces of one spacing design has none, and one with two clone families
        # has two.
        "spacing_designs": designs["designs"],
        "band_pairs": [f"{a}_vs_{b}" for a, b in designs["band_pairs"]],
        "clone_pairs": [f"{a}_vs_{b}" for a, b in designs["clone_pairs"]],
        "gates": GATES,
        "targets": TARGETS,
        "fonts": per_font,
        "comparison": comparison,
        "kern_probe_supplement": supplement,
        "missing": missing,
    }
    result["gate_sanity"] = gate_sanity(comparison)
    result["gate_sanity_kern_probe"] = gate_sanity(supplement["comparison"])
    result["sanity"] = run_sanity_checks(per_font, comparison)

    # 2026-12-09 (docs/BOUNDARIES.md §3): the written table carries no
    # measure-only face's own readings, and the band needs two or more of
    # them present for that to hold.
    from phene_type.model.population import measure_only_ids

    hidden = measure_only_ids(refs_dir)
    present = sorted(set(per_font) & hidden)
    if len(present) == 1:
        raise SystemExit(f"{present[0]} is the only measure-only face present: "
                         "the band would carry its readings; supply the "
                         "other drop-ins or none of them")
    result["_measured"] = list(per_font)
    result = withhold(result, hidden)
    # A debug render draws one face, so it is drawn on open faces only.
    measurers = {s: m for s, m in measurers.items() if s not in hidden}
    per_font = {s: d for s, d in per_font.items() if s not in hidden}

    if debug and measurers:
        renders = []
        debug_dir = out_dir / "debug"
        first = next(iter(measurers.values()))
        plan: list[tuple[FontPairGaps, str, int, bool]] = [
            (first, "nn", 0, False),
            (first, "minimum", 2, False),
        ]
        # A pair that actually kerns, so the kern-on path is eyeballed too.
        # Which face that is is read off the coverage table -- the one that
        # kerns the most pairs in this corpus -- because a face that kerns
        # nothing would draw two identical pictures and prove nothing.
        kerniest = max(
            per_font, key=lambda s: per_font[s]["kern_coverage"]["n_pairs_kerned"],
            default=None)
        if kerniest and per_font[kerniest]["kern_coverage"]["n_pairs_kerned"]:
            plan.append((measurers[kerniest], "ow", 0, True))
            plan.append((measurers[kerniest], "ow", 0, False))
        for measurer, text, index, kern in plan:
            run = measurer.shape(text, kern=kern)
            pair = f"{run[index]['glyph']}{run[index + 1]['glyph']}"
            name = (f"pair-gap-{measurer.slug}-{pair}"
                    f"-{'kernon' if kern else 'kernoff'}.png")
            renders.append(render_debug_pair(measurer, text, kern,
                                             debug_dir / name, index=index))
        result["debug_renders"] = renders

    if write:
        out_dir.mkdir(parents=True, exist_ok=True)
        json_path = out_dir / "pair-gaps.json"
        json_path.write_text(json.dumps(result, indent=2) + "\n")
        print(f"  -> {json_path}")
        md_path = out_dir / "pair-gaps.md"
        md_path.write_text(_markdown(result))
        print(f"  -> {md_path}")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--refs-dir", default=str(REPO / "refdata"))
    parser.add_argument("--out-dir", default=str(REPO / "refdata" / "metrics"))
    parser.add_argument("--rows", type=int, default=SAMPLE_ROWS,
                        help="sample rows across the spacing band (≥ 64)")
    parser.add_argument("--no-debug", action="store_true",
                        help="skip the debug renders")
    args = parser.parse_args(argv)
    if args.rows < 64:
        parser.error("--rows must be at least 64 (TEST-PLAN §c)")
    result = measure_all(args.refs_dir, args.out_dir, rows=args.rows,
                         debug=not args.no_debug)
    sanity = result["sanity"]
    for check in sanity["checks"]:
        if not check["pass"]:
            print(f"SANITY FAIL: {check['check']} — {check['detail']}",
                  file=sys.stderr)
    for state, entry in result["gate_sanity"].items():
        print(f"{state}: band mean {entry['band_mean']} max {entry['band_max']} "
              f"| clone mean {entry['clone_mean']} max {entry['clone_max']} "
              f"| gate {entry['gate_mean']}/{entry['gate_max']}")
    print(f"sanity: all_pass={sanity['all_pass']} "
          f"({sanity['n_failed']} failed of {len(sanity['checks'])})")
    return 0 if sanity["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
