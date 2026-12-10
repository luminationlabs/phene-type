"""TEST-PLAN §c — spacing quality, kern-off and kerned tiers.

Everything here runs on the **compiled OTF**, shaped with HarfBuzz, exactly as
TEST-PLAN §0 requires: judging the driver's in-memory numbers would let the
pipeline grade its own homework.  The gap definition, the sample rows and the
normalisation are the ones ``tools/measure_pair_gaps.py`` used to produce
``refdata/metrics/pair-gaps.{json,md}`` — the measured band the kern-off
gates are
anchored to — and both share the one exact profile primitive,
:func:`phene_type.render.profiles.row_extremes`.  ``tests/test_spacing.py``
asserts the two implementations agree pair-for-pair on a reference font, so
"reuse" here is checked rather than asserted.

The pair gap (TEST-PLAN §c, verbatim): for every adjacent glyph pair in the
shaped stream, the minimum horizontal ink distance between the left glyph's
right edge profile and the right glyph's left edge profile, over the rows where
**both** carry ink inside the spacing band, normalised by x-height.

The measurement band stays one x-height band
--------------------------------------------
ARCHITECTURE §9's spacing *engine* samples each glyph over its own frame's
band.  This module deliberately does not: :meth:`ShapedFont.profile` keeps the
single ``genome.spacing.band × x_height`` band, because it is applied
identically to our font and to every reference, and ``refdata/metrics/
pair-gaps.json``'s recorded disagreement band was measured with it — changing
the band would change what those numbers mean.  What the x-height band cannot
see is covered instead by :meth:`ShapedFont.full_extent_gap`, the collision
check over the pairs' whole ink.  TEST-PLAN §c carries the same note.

Partial corpora
---------------
§c's corpus is written for a finished a–z.  Until it is, every string is
**filtered to the glyphs the font actually has** and the coverage is reported
alongside the numbers (:attr:`SpacingReport.coverage`).  Filtering creates
adjacencies the reference measurement in ``refdata`` never saw — dropping
``p h i x`` from ``sphinx`` makes an ``s|n`` pair — so the references are
re-measured live on the *same filtered strings* rather than looked up.  With no
reference font present the deviation gates are skipped and reported as such;
the structural bands and the collision check still run, because they are
self-contained.

One design per fit-set role (TEST-PLAN §0)
------------------------------------------
Two metric clones -- one set of advances to the unit -- are one design, and
averaging them would be averaging a design with itself.  The fit set is the
selection rule's replication subset, one face per style class, so no two
members can be clones and every ROLE is its own design.
The per-pair
deviation is the **smallest** ``|ours − design|`` over the designs present:
§c scores against the best-matching reference, and a build is allowed to track
one design.  :func:`reference_designs` builds the list from the faces the
caller opened, so a machine with a partial population gets fewer columns.

Pairs are keyed by the **characters** that produced them, not by glyph name, so
the same pair joins across fonts whose glyph names differ.  A cluster that
covers more than one character (a face that ligates ``fi``) is dropped from
the comparison and counted in ``ligature_skips``.

The kerned tier
---------------
``evaluate(..., kern=True)`` scores §c's second column: the corpus grows by the
measured kern-pair probe list (:data:`KERN_PROBES`), both ours and the
references are shaped with the ``kern`` feature **on**, and the gate row
becomes :data:`KERNED_GATES` (mean ≤ 0.040, max ≤ 0.100).  Three checks exist
only at this tier:

* **our-vs-reference kern table** — every probe pair's kern, ours and each
  design's, read the same way out of every font: shape the pair with HarfBuzz
  kern-on and kern-off and difference the first glyph's advance.  Nothing
  consults our own :class:`~phene_type.spacing.kerning.KerningPlan`, so the table
  is also the proof that the generated GPOS is actually being applied.
* **kern cap** — no applied kern may exceed ``genome.kerning.max × upm``
  (§c's "kern values within ``genome.kerning.max``").
* **collisions, including out-of-band ink** — §c's pair gap is defined *within
  the spacing band*, so it cannot see two glyphs overlapping above the
  the kerned corpus adds ink that lives there (cap arms, ``T V W Y 7``), and
  kerning can only push glyphs together, so the kerned tier also measures each
  pair over the **full vertical overlap of the two ink bounding boxes**
  (:attr:`SpacingReport.full_extent_collisions`).  A negative full-extent gap
  is a real overlap in real text whatever the band says.

The population band (EVALUATION-POPULATION §2.3)
------------------------------------------------
The deviation above is a distance from a *fit set* of three close cousins,
and BOUNDARIES §2 rule 6 says a tolerance may not come from one.
``evaluate(..., population=...)`` adds the second reading, the spacing
counterpart of tier 2's ink envelope: each pair's gap against the range the
**wide population** sets that same pair over, measured by this very module on
75 faces and published as aggregates in
``refdata/wide/population-pairgaps.json``
(``tools/measure_population_pairgaps.py``).  It **adds** a column and changes
nothing: without the argument every number, key and line of markdown is what
it was, and the reference-band deviation and its gates are untouched either
way — re-cutting §c's gates over the population is its own recorded decision
(TEST-PLAN §0's population-band note, design §2.4).

The reading is two-sided and *both* sides are findings, which is where it
differs from tier 2's soft IoU: a pair inside the population's p05–p95 is set
the way real faces set it, a pair below p05 is **tighter than the whole
population** and one above p95 is **looser than the whole population**.  The
report says which side, per pair and in the summary, because the two are
opposite defects with opposite fixes.
"""

from __future__ import annotations

import io
import json
import math
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping, Sequence

import uharfbuzz as hb
from fontTools.ttLib import TTFont

from phene_type.evaluate.raster import _CubicPen
from phene_type.render.base import PROFILE_ROWS
from phene_type.render.profiles import DEFAULT_BAND, row_extremes

__all__ = [
    "CORPUS",
    "GATES",
    "KERNED_CORPUS",
    "KERNED_GATES",
    "KERN_PROBES",
    "POPULATION_MIN_FACES",
    "POPULATION_PAIRGAPS_PATH",
    "REFERENCE_KERN_PROBES",
    "reference_designs",
    "SIDEBEARING_GATE",
    "STRUCTURAL_BANDS",
    "TARGETS",
    "PairGap",
    "ShapedFont",
    "ShapedGlyph",
    "SpacingReport",
    "evaluate",
    "filter_text",
    "load_population_pairgaps",
    "load_reference_fonts",
    "markdown",
]

#: TEST-PLAN §c's running corpus at the kern-off tier.  The kern-pair probe
#: list is deliberately absent: it exists to exercise kerning, which the
#: kern-off tier does not ship.
CORPUS: tuple[str, ...] = (
    "hamburgevons",
    "minimum",
    "nnnnnn",
    "oooooo",
    "nonono",
    "sphinx of black quartz judge my vow",
    "how vexingly quick daft zebras jump",
    "the five boxing wizards jump quickly",
    "nn no on oo nono anon",
)

#: TEST-PLAN §c's kern-pair probe list, verbatim: the lowercase probes, the
#: cap pairs, and the four ``AW LV LY Wa`` that ``refdata/metrics/*.json``
#: measures a reference kern for.  Every string is exactly one pair, so a probe
#: contributes exactly one measurement.
KERN_PROBES: tuple[str, ...] = (
    "va", "av", "vo", "ov", "wa", "aw", "ya", "ay", "ta", "to",
    "r.", "r,", "y.", "y,",
    "AV", "AW", "AT", "AY", "LT", "LV", "LY", "PA", "TA", "Ta", "Te", "To",
    "Tr", "Ty", "VA", "Va", "Vo", "WA", "Wa", "We", "Yo",
)

#: The 27 pairs the per-face metric profiles carry a measured kern for
#: (refdata §6).  The coverage sanity check —
#: "of the 27 measured probe pairs, ≥ 23 receive a kern of the measured sign" —
#: counts over these.
REFERENCE_KERN_PROBES: tuple[str, ...] = (
    "AT", "AV", "AW", "AY", "LT", "LV", "LY", "PA", "TA", "Ta", "Te", "To",
    "Tr", "Ty", "VA", "Va", "Vo", "WA", "Wa", "We", "Yo", "av", "aw", "ay",
    "f)", "r,", "v,",
)

#: The coverage sanity floor (the references kern 23-25 of 27).
KERN_COVERAGE_MIN = 23

#: §c's kern-off gate row, in x-heights.
GATES: Mapping[str, float] = {"mean": 0.050, "max": 0.120}
#: §c's kerned gate row, in x-heights.
KERNED_GATES: Mapping[str, float] = {"mean": 0.040, "max": 0.100}
#: §c's aspirational targets: reported, never enforced (TEST-PLAN §0 records
#: that they sit *inside* the measured inter-reference band).
TARGETS: Mapping[str, float] = {"mean": 0.025, "max": 0.060}
#: §c's third row: per-glyph ``lsb + rsb`` vs the reference class means.
SIDEBEARING_GATE = 0.06

#: The kerned tier's corpus: §c's running strings plus the probe list.
KERNED_CORPUS: tuple[str, ...] = CORPUS + KERN_PROBES

#: Rows sampled across a pair's full ink overlap for the out-of-band collision
#: check.  Same count as the band profile, so the two are comparably fine.
FULL_EXTENT_ROWS = PROFILE_ROWS

#: §c's five measured structural bands (hard gates kern-off; refdata §5).
STRUCTURAL_BANDS: Mapping[str, tuple[float, float]] = {
    "n_sidebearing_over_stem": (0.70, 0.90),
    "o_lsb_over_n_lsb": (0.42, 0.68),
    "no_over_nn": (0.70, 0.85),
    "oo_over_nn": (0.50, 0.68),
    "nn_gap_over_xheight": (0.24, 0.30),
}

def reference_designs(references: Sequence[object]
                      ) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """The spacing *designs* §c scores against: one per fit-set ROLE present.

    TEST-PLAN §0 groups metric clones -- faces sharing one set of advances to
    the unit -- into a single design, because averaging them would be averaging
    a design with itself.  The fit set is the selection rule's replication
    subset, one face per style class, so no two members can be clones of each
    other and every role is its own design; and the designs are read off the
    faces the caller actually opened, so a machine with a partial population
    gets fewer columns rather than empty ones.  The grouping machinery is kept
    (a design is a *list* of labels whose values are averaged), because the day
    a subset does contain two clones the answer must still be "one design" --
    and that will be decided by measuring their advances, never by recognising
    their names.
    """
    return tuple((font.label, (font.label,)) for font in references)

#: Glyphs that end a pair rather than forming one.
SKIP_GLYPHS = frozenset({"space", "uni0020", "nbspace", ".notdef"})

#: Where ``tools/measure_population_pairgaps.py`` writes §c's population band.
#: Beside ``population-band.json`` and, like it, not installed: it needs the
#: wide corpus, which BOUNDARIES §3 keeps out of version control.
POPULATION_PAIRGAPS_PATH = Path("refdata/wide/population-pairgaps.json")
#: Fewer faces than this state no range — p05 and p95 would be the samples
#: themselves — so a pair the population barely shapes gets no band at all
#: rather than a band of two numbers.  The tool applies it when writing and
#: :func:`evaluate` re-applies it when reading, so a hand-edited artifact
#: cannot smuggle a two-face "population" past the report.
POPULATION_MIN_FACES = 3


# ---------------------------------------------------------------------------
# a font that can be shaped and profiled
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ShapedGlyph:
    """One glyph in a shaped run, at upm scale."""

    glyph: str
    text: str
    cluster: int
    origin: float
    advance: float


@dataclass(frozen=True)
class PairGap:
    """One adjacent pair's gap, in font units and x-heights."""

    left: str
    right: str
    gap_units: float
    gap: float
    context: str


class ShapedFont:
    """Shapes and profiles one face — ours or a reference — identically.

    Constructed from raw font bytes so the in-memory OTF the driver just built
    and a file on disk go down exactly the same path.
    """

    def __init__(self, data: bytes, *, label: str, face_index: int = 0,
                 x_height: float | None = None,
                 band: Sequence[float] = DEFAULT_BAND,
                 rows: int = PROFILE_ROWS):
        self.label = label
        self.data = data
        self.face_index = face_index
        self.ttfont = TTFont(io.BytesIO(data), fontNumber=face_index,
                             lazy=True)
        self.upem = int(self.ttfont["head"].unitsPerEm)
        self.x_height = float(x_height if x_height is not None
                              else self._measure_x_height())
        self.band = (float(band[0]), float(band[1]))
        self.rows = int(rows)
        self.glyph_set = self.ttfont.getGlyphSet()
        self.glyph_order = self.ttfont.getGlyphOrder()
        self.hmtx = self.ttfont["hmtx"]
        self.cmap = self.ttfont.getBestCmap()
        low = self.band[0] * self.x_height
        high = self.band[1] * self.x_height
        step = (high - low) / self.rows
        self._ys = [low + (index + 0.5) * step for index in range(self.rows)]
        self._profiles: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {}
        self._contours: dict[str, tuple] = {}
        self._ink_bounds: dict[str, tuple[float, float] | None] = {}
        self._full_profiles: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {}
        self._full_ys: list[float] | None = None
        self._hb: hb.Font | None = None

    # -- construction ----------------------------------------------------
    @classmethod
    def from_ttfont(cls, font: TTFont, *, label: str, **options) -> "ShapedFont":
        buffer = io.BytesIO()
        font.save(buffer)
        return cls(buffer.getvalue(), label=label, **options)

    @classmethod
    def from_path(cls, path: Path | str, *, label: str, face_index: int = 0,
                  x_height: float | None = None, **options) -> "ShapedFont":
        return cls(Path(path).read_bytes(), label=label, face_index=face_index,
                   x_height=x_height, **options)

    def _measure_x_height(self) -> float:
        os2 = self.ttfont["OS/2"] if "OS/2" in self.ttfont else None
        value = getattr(os2, "sxHeight", None) if os2 is not None else None
        if value:
            return float(value)
        from fontTools.pens.boundsPen import BoundsPen

        glyph_set = self.ttfont.getGlyphSet()
        name = self.ttfont.getBestCmap().get(ord("x"))
        if name is None:
            raise ValueError(f"{self.label}: no x-height and no 'x' to measure")
        pen = BoundsPen(glyph_set)
        glyph_set[name].draw(pen)
        return float(pen.bounds[3])

    # -- geometry --------------------------------------------------------
    def has_char(self, char: str) -> bool:
        return ord(char) in self.cmap

    @property
    def characters(self) -> frozenset[str]:
        return frozenset(chr(code) for code in self.cmap
                         if 0x20 <= code < 0x7F)

    def contours(self, glyph_name: str):
        cached = self._contours.get(glyph_name)
        if cached is None:
            pen = _CubicPen(self.glyph_set)
            self.glyph_set[glyph_name].draw(pen)
            cached = tuple(pen.contours)
            self._contours[glyph_name] = cached
        return cached

    def profile(self, glyph_name: str
                ) -> tuple[tuple[float, ...], tuple[float, ...]]:
        """``(left, right)`` ink extremes per band row; ``±inf`` where no ink."""
        cached = self._profiles.get(glyph_name)
        if cached is None:
            contours = self.contours(glyph_name)
            extremes = [row_extremes(contours, y) for y in self._ys]
            cached = (tuple(e[0] for e in extremes),
                      tuple(e[1] for e in extremes))
            self._profiles[glyph_name] = cached
        return cached

    def sidebearings(self, char: str) -> tuple[float, float] | None:
        """``(lsb, rsb)`` from ``hmtx`` and the ink bbox, in x-heights."""
        name = self.cmap.get(ord(char))
        if name is None:
            return None
        from fontTools.pens.boundsPen import BoundsPen

        pen = BoundsPen(self.glyph_set)
        self.glyph_set[name].draw(pen)
        if pen.bounds is None:
            return None
        advance = float(self.hmtx[name][0])
        return (pen.bounds[0] / self.x_height,
                (advance - pen.bounds[2]) / self.x_height)

    # -- shaping ---------------------------------------------------------
    def _font(self) -> hb.Font:
        if self._hb is None:
            face = hb.Face(hb.Blob(self.data), self.face_index)
            font = hb.Font(face)
            font.scale = (self.upem, self.upem)
            self._hb = font
        return self._hb

    def shape(self, text: str, *, kern: bool = False) -> list[ShapedGlyph]:
        """The shaped run at upm scale, pen origins accumulated."""
        buffer = hb.Buffer()
        buffer.add_str(text)
        buffer.guess_segment_properties()
        hb.shape(self._font(), buffer, {"kern": kern})
        out: list[ShapedGlyph] = []
        pen = 0.0
        for info, position in zip(buffer.glyph_infos, buffer.glyph_positions):
            name = (self.glyph_order[info.codepoint]
                    if info.codepoint < len(self.glyph_order)
                    else f"gid{info.codepoint}")
            out.append(ShapedGlyph(glyph=name, text=text,
                                   cluster=int(info.cluster),
                                   origin=pen + position.x_offset,
                                   advance=float(position.x_advance)))
            pen += position.x_advance
        return out

    # -- the measurement -------------------------------------------------
    def pair_gaps(self, text: str, *, kern: bool = False
                  ) -> dict[tuple[str, str], PairGap]:
        """Every adjacent pair's gap in one shaped string, keyed by characters.

        Clusters spanning more than one character (a ligature) are dropped:
        there is no character pair to join on across fonts.
        """
        run = self.shape(text, kern=kern)
        out: dict[tuple[str, str], PairGap] = {}
        for index in range(len(run) - 1):
            left, right = run[index], run[index + 1]
            if left.glyph in SKIP_GLYPHS or right.glyph in SKIP_GLYPHS:
                continue
            left_span = right.cluster - left.cluster
            next_cluster = (run[index + 2].cluster if index + 2 < len(run)
                            else len(text))
            if left_span != 1 or next_cluster - right.cluster != 1:
                continue                      # ligature or reordering
            left_char, right_char = text[left.cluster], text[right.cluster]
            if left_char == " " or right_char == " ":
                continue
            gap = self._min_gap(left.glyph, right.glyph,
                                right.origin - left.origin)
            if gap is None:
                continue                      # no vertical overlap
            out[(left_char, right_char)] = PairGap(
                left=left_char, right=right_char, gap_units=gap,
                gap=gap / self.x_height,
                context=f"{text}@{left.cluster}")
        return out

    def _min_gap(self, left: str, right: str, delta: float) -> float | None:
        """§c's gap: min ink distance over the rows where both carry ink."""
        _, left_right = self.profile(left)
        right_left, _ = self.profile(right)
        best: float | None = None
        for l_value, r_value in zip(left_right, right_left):
            if not (math.isfinite(l_value) and math.isfinite(r_value)):
                continue
            gap = delta + r_value - l_value
            if best is None or gap < best:
                best = gap
        return best

    # -- the kerned tier -------------------------------------------------
    def kern_of(self, text: str) -> float | None:
        """The kern this font applies to a two-character string, in units.

        Read the way every font is read — shape kern-on and kern-off and
        difference the **run's total** advance — so ours and the references are
        measured by one method, and so a kern that fails to reach GPOS shows up
        as a zero here however good the plan was.  ``None`` when the string does
        not shape to exactly two glyphs in both modes (a missing glyph, or a
        ligature).

        The *total* advance, not the first glyph's: HarfBuzz's legacy ``kern``
        machine (a face with an Apple ``kern`` table and no GPOS) splits a
        kern between the two glyphs' advances, so reading only the first
        reports half of it, while a GPOS ``PairPos`` puts the whole value on
        the first.  Summing the run is the reading that is right for both, and
        it is the same quantity ``tools/measure_refs.py`` reports as
        ``advance_with_kern − advance_without_kern``.
        """
        if len(text) != 2 or not all(self.has_char(c) for c in text):
            return None
        on = self.shape(text, kern=True)
        off = self.shape(text, kern=False)
        if len(on) != 2 or len(off) != 2:
            return None
        return float(sum(g.advance for g in on) - sum(g.advance for g in off))

    def ink_bounds(self, glyph_name: str) -> tuple[float, float] | None:
        """``(min y, max y)`` of a glyph's ink, in font units."""
        cached = self._ink_bounds.get(glyph_name)
        if glyph_name not in self._ink_bounds:
            ys = [y for contour in self.contours(glyph_name)
                  for cubic in contour for _, y in cubic]
            cached = (min(ys), max(ys)) if ys else None
            self._ink_bounds[glyph_name] = cached
        return cached

    def _full_rows(self) -> list[float]:
        """A font-wide row grid spanning every glyph's ink, sampled once."""
        if self._full_ys is None:
            lows: list[float] = []
            highs: list[float] = []
            for char in sorted(self.characters):
                name = self.cmap.get(ord(char))
                if name is None or name in SKIP_GLYPHS:
                    continue
                bounds = self.ink_bounds(name)
                if bounds is not None:
                    lows.append(bounds[0])
                    highs.append(bounds[1])
            if not lows:
                self._full_ys = []
            else:
                low, high = min(lows), max(highs)
                step = (high - low) / FULL_EXTENT_ROWS
                self._full_ys = [low + (index + 0.5) * step
                                 for index in range(FULL_EXTENT_ROWS)]
        return self._full_ys

    def full_profile(self, glyph_name: str
                     ) -> tuple[tuple[float, ...], tuple[float, ...]]:
        """``(left, right)`` ink extremes on the font-wide grid; ``±inf`` if none.

        The band profile deliberately stops at the spacing band; this one covers
        every row any glyph in the font draws on, which is what a collision has
        to be measured over.
        """
        cached = self._full_profiles.get(glyph_name)
        if cached is None:
            contours = self.contours(glyph_name)
            extremes = [row_extremes(contours, y) for y in self._full_rows()]
            cached = (tuple(e[0] for e in extremes),
                      tuple(e[1] for e in extremes))
            self._full_profiles[glyph_name] = cached
        return cached

    def full_extent_gap(self, left: str, right: str, delta: float
                        ) -> float | None:
        """Min ink distance over the pair's whole vertical overlap, not the band.

        §c's gap is deliberately band-limited; this is the check that two
        glyphs do not actually overlap *above* it (cap arms) or *below* it
        (descenders).  ``None`` when the two inks share no sampled row.
        """
        _, left_right = self.full_profile(left)
        right_left, _ = self.full_profile(right)
        best: float | None = None
        for l_value, r_value in zip(left_right, right_left):
            if not (math.isfinite(l_value) and math.isfinite(r_value)):
                continue
            gap = delta + r_value - l_value
            if best is None or gap < best:
                best = gap
        return best

    def overhangs(self) -> dict[str, tuple[float, float]]:
        """Per character, ``(lsb, rsb)`` in x-heights where either is negative.

        A negative sidebearing means the glyph's ink leaves its own advance, so
        it sits on top of whatever it is set beside — in *every* context, before
        any kerning.  Reported by character, sorted.
        """
        out: dict[str, tuple[float, float]] = {}
        for char in sorted(self.characters):
            sides = self.sidebearings(char)
            if sides is None:
                continue
            if sides[0] < 0.0 or sides[1] < 0.0:
                out[char] = sides
        return out

    def full_extent_pair_gaps(self, chars: Sequence[str], *, kern: bool = False
                              ) -> dict[tuple[str, str], float]:
        """Full-extent gap for every *ordered* pair of ``chars``, in x-heights.

        Not only the corpus's adjacencies: TEST-PLAN §c asks for no collision
        "anywhere", and a font whose ``T`` overlaps a following ``T`` is broken
        whether or not the corpus happens to contain ``TT``.
        """
        out: dict[tuple[str, str], float] = {}
        for left in chars:
            for right in chars:
                pair = self.shape(left + right, kern=kern)
                if len(pair) != 2:
                    continue
                gap = self.full_extent_gap(pair[0].glyph, pair[1].glyph,
                                           pair[1].origin - pair[0].origin)
                if gap is not None:
                    out[(left, right)] = gap / self.x_height
        return out

    def corpus_gaps(self, corpus: Sequence[str], *, kern: bool = False
                    ) -> dict[tuple[str, str], PairGap]:
        """Union over the corpus; a repeated pair keeps its first measurement.

        A pair gap depends only on the two outlines and the (kerned) advance,
        so a repeat is the same number — ``tools/measure_pair_gaps.py`` proves
        that on the references and ``tests/test_spacing.py`` re-proves it here.
        """
        out: dict[tuple[str, str], PairGap] = {}
        for text in corpus:
            for key, value in self.pair_gaps(text, kern=kern).items():
                out.setdefault(key, value)
        return out


# ---------------------------------------------------------------------------
# corpus filtering
# ---------------------------------------------------------------------------

def filter_text(text: str, available: Iterable[str]) -> str:
    """``text`` with unavailable characters dropped and spaces collapsed."""
    keep = set(available)
    kept: list[str] = []
    for char in text:
        if char == " ":
            if kept and kept[-1] != " ":
                kept.append(char)
            continue
        if char in keep:
            kept.append(char)
    while kept and kept[-1] == " ":
        kept.pop()
    return "".join(kept)


def _filtered_corpus(corpus: Sequence[str], available: Iterable[str]
                     ) -> tuple[list[str], list[dict]]:
    keep = set(available)
    texts: list[str] = []
    coverage: list[dict] = []
    for text in corpus:
        filtered = filter_text(text, keep)
        letters = [c for c in text if c != " "]
        kept = [c for c in filtered if c != " "]
        coverage.append({
            "text": text,
            "filtered": filtered,
            "characters": len(letters),
            "kept": len(kept),
            "coverage": round(len(kept) / len(letters), 4) if letters else 0.0,
        })
        if len(kept) >= 2:
            texts.append(filtered)
    return texts, coverage


def load_reference_fonts(directory: Path | str = "refdata"
                         ) -> list[ShapedFont]:
    """Every reference face present, wrapped as a :class:`ShapedFont`."""
    from phene_type.evaluate.raster import load_font

    from phene_type.evaluate.specimen import reference_files

    directory = Path(directory)
    out: list[ShapedFont] = []
    for label, path, options in reference_files(directory):
        if not path.exists():
            continue
        try:
            reference = load_font(path, label=label, **options)
            out.append(ShapedFont.from_path(path, label=label,
                                            face_index=reference.face_index,
                                            x_height=reference.x_height))
        except Exception:               # pragma: no cover - a damaged file
            continue
    return out


def load_population_pairgaps(path: Path | str = POPULATION_PAIRGAPS_PATH
                             ) -> dict:
    """§c's population band, or ``{}`` when it has not been measured.

    Written by ``tools/measure_population_pairgaps.py``.  Aggregates only, per
    BOUNDARIES §3: per kern mode, per pair, an ``n``, a median and the 5th and
    95th percentiles of the gaps the population sets that pair — never a
    face's own row, and no face named.  ``{}`` on a clean clone, which is the
    normal case: the wide corpus is not version-controlled.
    """
    path = Path(path)
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _population_band(population: Mapping | Path | str | None, tier: str
                     ) -> tuple[Mapping, Mapping[str, Mapping]]:
    """``(the artifact, its rows for this tier)``, from a mapping or a path.

    The rows are keyed by :attr:`SpacingReport.tier`'s own strings —
    ``tools/measure_population_pairgaps.py`` writes ``kern-off`` and
    ``kerned`` for exactly that reason, so no translation table stands between
    the two halves of one measurement.
    """
    if isinstance(population, (str, Path)):
        population = load_population_pairgaps(population)
    if not population:
        return {}, {}
    return population, (population.get("pairs") or {}).get(tier, {})

@dataclass
class SpacingReport:
    """TEST-PLAN §c's numbers, verdicts and the evidence behind them."""

    genome: str
    renderer: str
    references: tuple[str, ...] = ()
    #: The spacing designs the pairs were scored against, in column order.
    #: One per fit-set ROLE present; see :func:`reference_designs`.
    designs: tuple[str, ...] = ()
    tier: str = "kern-off"
    coverage: list = field(default_factory=list)
    pairs: dict = field(default_factory=dict)
    deviation: dict = field(default_factory=dict)
    sidebearings: dict = field(default_factory=dict)
    structural: dict = field(default_factory=dict)
    collisions: list = field(default_factory=list)
    full_extent_collisions: list = field(default_factory=list)
    kerns: dict = field(default_factory=dict)
    kern_summary: dict = field(default_factory=dict)
    #: EVALUATION-POPULATION §2.3's reading, present only when ``evaluate``
    #: was given a ``population``: the summary counts (in band / tighter /
    #: looser) and the provenance of the band they were read from.  The
    #: per-pair numbers live in :attr:`pairs`, beside the reference-band ones.
    population: dict = field(default_factory=dict)
    failures: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    @property
    def kerned(self) -> bool:
        return self.tier == "kerned"

    @property
    def gates(self) -> Mapping[str, float]:
        """The gate row this tier is scored against (§c's two columns)."""
        return KERNED_GATES if self.kerned else GATES

    @property
    def passed(self) -> bool:
        return not self.failures

    def to_json(self) -> str:
        # the population block is emitted only when it was measured: with no
        # ``population=`` argument this file carries no such key, which is the
        # promise the module docstring makes about that argument.
        population = ({"population": self.population} if self.population
                      else {})
        return json.dumps({
            **population,
            "genome": self.genome,
            "renderer": self.renderer,
            "tier": self.tier,
            "references": list(self.references),
            "designs": list(self.designs),
            "gates": dict(self.gates),
            "targets": dict(TARGETS),
            "sidebearing_gate": SIDEBEARING_GATE,
            "structural_bands": {k: list(v)
                                 for k, v in STRUCTURAL_BANDS.items()},
            "coverage": self.coverage,
            "pairs": self.pairs,
            "deviation": self.deviation,
            "sidebearings": self.sidebearings,
            "structural": self.structural,
            "collisions": self.collisions,
            "full_extent_collisions": self.full_extent_collisions,
            "kerns": self.kerns,
            "kern_summary": self.kern_summary,
            "failures": self.failures,
            "notes": self.notes,
            "passed": self.passed,
        }, indent=2, sort_keys=True) + "\n"


def _design_gaps(references: Sequence[ShapedFont], corpus: Sequence[str],
                 *, kern: bool = False
                 ) -> dict[str, dict[tuple[str, str], float]]:
    """Per design, per pair, the gap in x-heights (clones averaged)."""
    per_font = {font.label: font.corpus_gaps(corpus, kern=kern)
                for font in references}
    designs: dict[str, dict[tuple[str, str], float]] = {}
    for design, labels in reference_designs(references):
        present = [per_font[label] for label in labels if label in per_font]
        if not present:
            continue
        keys = set().union(*(set(entry) for entry in present))
        values: dict[tuple[str, str], float] = {}
        for key in keys:
            measured = [entry[key].gap for entry in present if key in entry]
            if measured:
                values[key] = statistics.fmean(measured)
        designs[design] = values
    return designs


def _design_sidebearings(references: Sequence[ShapedFont], chars: Iterable[str]
                         ) -> dict[str, dict[str, float]]:
    """Per design, per character, ``lsb + rsb`` in x-heights."""
    designs: dict[str, dict[str, float]] = {}
    for design, labels in reference_designs(references):
        fonts = [f for f in references if f.label in labels]
        if not fonts:
            continue
        values: dict[str, float] = {}
        for char in chars:
            measured = []
            for font in fonts:
                sides = font.sidebearings(char)
                if sides is not None:
                    measured.append(sides[0] + sides[1])
            if measured:
                values[char] = statistics.fmean(measured)
        designs[design] = values
    return designs


def evaluate(font: TTFont, *, genome: str, renderer: str,
             references: Sequence[ShapedFont] | None = None,
             refdata: Path | str = "refdata",
             corpus: Sequence[str] | None = None,
             stem: float | None = None,
             kern: bool = False,
             kern_cap_units: float | None = None,
             population: Mapping | Path | str | None = None) -> SpacingReport:
    """Score TEST-PLAN §c on a compiled font.

    ``kern=False`` is the kern-off tier (§c's running corpus, gates
    :data:`GATES`); ``kern=True`` is the kerned tier (kern-on, the corpus plus
    :data:`KERN_PROBES`, gates :data:`KERNED_GATES`, plus the kern table, the
    cap check and the full-extent collision check).  ``kern_cap_units`` is
    ``genome.kerning.max × upm``; when given, every applied kern is checked
    against it.

    ``population`` adds EVALUATION-POPULATION §2.3's reading beside the
    reference-band deviation — the loaded
    ``refdata/wide/population-pairgaps.json`` (or a path to it,
    :func:`load_population_pairgaps`).  Each pair then also carries the range
    the wide population sets it over and which side of that range ours is on,
    and :attr:`SpacingReport.population` carries the counts.  It **gates
    nothing**: the population band is evidence about §c's tolerance, and
    re-cutting §c's thresholds over it is its own recorded decision (TEST-PLAN
    §0). Omit it and every output is exactly what it was.
    """
    ours = ShapedFont.from_ttfont(font, label="phene-type")
    if references is None:
        references = load_reference_fonts(refdata)
    if corpus is None:
        corpus = KERNED_CORPUS if kern else CORPUS
    gates = KERNED_GATES if kern else GATES
    report = SpacingReport(genome=genome, renderer=renderer,
                           tier="kerned" if kern else "kern-off",
                           references=tuple(f.label for f in references),
                           designs=tuple(d for d, _ in
                                         reference_designs(references)))

    available = ours.characters
    texts, coverage = _filtered_corpus(corpus, available)
    report.coverage = coverage
    if not texts:
        report.failures.append("§c no corpus string survives the glyph filter")
        return report

    our_gaps = ours.corpus_gaps(texts, kern=kern)
    report.collisions = sorted(f"{a}|{b}" for (a, b), gap in our_gaps.items()
                               if gap.gap < 0.0)
    if report.collisions:
        report.failures.append(
            f"§c collision: negative pair gap on {', '.join(report.collisions)}")

    if kern:
        _kern_table(ours, references, report, cap_units=kern_cap_units)
        _full_extent_collisions(ours, texts, report, kern=kern)

    # --- deviation vs the best-matching design ---------------------------
    designs = _design_gaps(references, texts, kern=kern) if references else {}
    band, band_pairs = _population_band(population, report.tier)
    rows: dict[str, dict] = {}
    deviations: list[float] = []
    for key in sorted(our_gaps):
        entry = our_gaps[key]
        row: dict[str, object] = {"ours": round(entry.gap, 5),
                                  "ours_units": round(entry.gap_units, 2),
                                  "context": entry.context}
        best: tuple[str, float] | None = None
        for design, values in designs.items():
            if key not in values:
                continue
            row[design] = round(values[key], 5)
            deviation = abs(entry.gap - values[key])
            if best is None or deviation < best[1]:
                best = (design, deviation)
        if best is not None:
            row["best"] = best[0]
            row["deviation"] = round(best[1], 5)
            deviations.append(best[1])
        pair_key = f"{key[0]}|{key[1]}"
        _population_row(row, entry.gap, band_pairs.get(pair_key))
        rows[pair_key] = row
    report.pairs = rows
    if population is not None:
        _population_summary(report, band)

    if deviations:
        worst = max(rows, key=lambda k: rows[k].get("deviation", -1.0))
        report.deviation = {
            "n_pairs": len(deviations),
            "mean": round(statistics.fmean(deviations), 5),
            "median": round(statistics.median(deviations), 5),
            "max": round(max(deviations), 5),
            "worst_pair": worst,
        }
        if report.deviation["mean"] > gates["mean"]:
            report.failures.append(
                f"§c mean pair-gap deviation {report.deviation['mean']} > "
                f"{gates['mean']}")
        if report.deviation["max"] > gates["max"]:
            report.failures.append(
                f"§c max pair-gap deviation {report.deviation['max']} > "
                f"{gates['max']} (worst pair {worst})")
    else:
        report.notes.append(
            "no reference font present: §c's deviation gates were skipped "
            "(TEST-PLAN §0 — the tracked JSON aggregates do not cover the "
            "filtered strings a partial corpus produces)")

    # --- §c row 3: lsb + rsb vs the reference class means -----------------
    # every glyph, not only the letters: §c says "per-glyph", and punctuation
    # is where the profile-area method is weakest (see the low-ink note below)
    letters = sorted(available)
    reference_sides = (_design_sidebearings(references, letters)
                       if references else {})
    side_rows: dict[str, dict] = {}
    side_deviations: list[float] = []
    for char in letters:
        sides = ours.sidebearings(char)
        if sides is None:
            continue
        total = sides[0] + sides[1]
        row = {"ours": round(total, 5),
               "lsb": round(sides[0], 5), "rsb": round(sides[1], 5)}
        best_deviation: float | None = None
        for design, values in reference_sides.items():
            if char not in values:
                continue
            row[design] = round(values[char], 5)
            deviation = abs(total - values[char])
            if best_deviation is None or deviation < best_deviation:
                best_deviation = deviation
        if best_deviation is not None:
            row["deviation"] = round(best_deviation, 5)
            side_deviations.append(best_deviation)
        side_rows[char] = row
    if side_deviations:
        mean_deviation = statistics.fmean(side_deviations)
        report.sidebearings = {
            "glyphs": side_rows,
            "mean_abs_deviation": round(mean_deviation, 5),
            "max_abs_deviation": round(max(side_deviations), 5),
            "gate": SIDEBEARING_GATE,
        }
        if mean_deviation > SIDEBEARING_GATE:
            report.failures.append(
                f"§c sidebearing check: mean abs deviation "
                f"{round(mean_deviation, 5)} > {SIDEBEARING_GATE}")
    else:
        report.sidebearings = {"glyphs": side_rows}

    report.structural = _structural(ours, report, stem=stem)
    _note_low_ink_glyphs(ours, report)
    return report


# ---------------------------------------------------------------------------
# the population band (EVALUATION-POPULATION §2.3)
# ---------------------------------------------------------------------------

def _population_row(row: dict, gap: float, entry: Mapping | None) -> None:
    """Place one pair's gap against the population's range, in ``row``.

    Nothing is added when the population has no row for the pair (§c's filter
    can invent an adjacency the corpus never had — see the module docstring on
    partial corpora) or when it has too few faces to state a range
    (:data:`POPULATION_MIN_FACES`).  A missing column is honest; a band built
    from two faces would not be.

    ``below`` and ``above`` are the words
    :mod:`phene_type.evaluate.envelope` uses for the two sides of a population
    range, kept identical so one vocabulary covers both tiers.  Here they mean
    tighter, and looser, than every face in the population.
    """
    if not entry or int(entry.get("n", 0)) < POPULATION_MIN_FACES:
        return
    low, high = float(entry["p05"]), float(entry["p95"])
    row["population"] = [round(low, 5), round(high, 5)]
    row["population_median"] = round(float(entry["median"]), 5)
    row["population_n"] = int(entry["n"])
    if gap < low:
        row["population_side"] = "below"
        row["population_outside"] = round(gap - low, 5)
    elif gap > high:
        row["population_side"] = "above"
        row["population_outside"] = round(gap - high, 5)
    else:
        row["population_side"] = "in"


def _population_summary(report: SpacingReport, band: Mapping) -> None:
    """The counts, and the provenance of the band they were read from.

    Both sides are counted separately and neither is folded into a verdict:
    below the range is a pair set tighter than **any** of the faces sets it,
    above it is a pair set looser than any of them, and the two are opposite
    defects with opposite fixes.  No gate reads these numbers — §c's gates
    still come from ``refdata/metrics/pair-gaps.json``, and re-cutting them
    over the population is its own recorded decision (TEST-PLAN §0).
    """
    banded = [(key, row) for key, row in report.pairs.items()
              if "population_side" in row]
    if not banded:
        report.notes.append(
            "population band: no row for this tier — "
            "refdata/wide/population-pairgaps.json is unmeasured or covers "
            "none of the pairs measured here (the wide corpus is not "
            "version-controlled, BOUNDARIES §3; regenerate it with "
            "tools/fetch_fonts.py + tools/measure_population_pairgaps.py)")
        return
    sides = [row["population_side"] for _, row in banded]
    outside = [(key, row) for key, row in banded
               if row["population_side"] != "in"]
    summary: dict[str, object] = {
        "source": str(POPULATION_PAIRGAPS_PATH),
        "tier": report.tier,
        "n_faces": ((band.get("population") or {})
                    .get("n_faces_measured", {}).get(report.tier)),
        "pairs_compared": len(banded),
        "pairs_unbanded": len(report.pairs) - len(banded),
        "pairs_in_band": sides.count("in"),
        "pairs_below_band": sides.count("below"),
        "pairs_above_band": sides.count("above"),
    }
    if outside:
        # the pair furthest outside on each side, named so a reader has
        # somewhere to look rather than only a count
        below = [e for e in outside if e[1]["population_side"] == "below"]
        above = [e for e in outside if e[1]["population_side"] == "above"]
        if below:
            summary["tightest_pair"] = min(
                below, key=lambda e: e[1]["population_outside"])[0]
        if above:
            summary["loosest_pair"] = max(
                above, key=lambda e: e[1]["population_outside"])[0]
    report.population = summary


# ---------------------------------------------------------------------------
# the kerned tier's own checks
# ---------------------------------------------------------------------------

def _design_kerns(references: Sequence[ShapedFont], probes: Sequence[str]
                  ) -> dict[str, dict[str, float]]:
    """Per design, per probe pair, the kern in **ems** (clones averaged).

    Ems, not x-heights: ``genome.kerning.max`` is an em ratio and
    ``refdata/metrics/*.json`` reports kerns in per-mille of em, so this is the
    unit the comparison is already written in everywhere else.
    """
    designs: dict[str, dict[str, float]] = {}
    for design, labels in reference_designs(references):
        fonts = [font for font in references if font.label in labels]
        if not fonts:
            continue
        values: dict[str, float] = {}
        for probe in probes:
            measured = []
            for font in fonts:
                kern = font.kern_of(probe)
                if kern is not None:
                    measured.append(kern / font.upem)
            if measured:
                values[probe] = statistics.fmean(measured)
        designs[design] = values
    return designs


def _kern_table(ours: ShapedFont, references: Sequence[ShapedFont],
                report: SpacingReport, *, cap_units: float | None) -> None:
    """Our kerns beside the references', the cap check, and coverage sanity.

    Every kern here is *applied* kern, read out of the compiled font by
    shaping; nothing trusts the plan.  The probe set is §c's list plus the 27
    pairs ``refdata`` measures a reference kern for, so both the gate's list
    and the milestone's coverage list are covered by one measurement.
    """
    probes = tuple(sorted(set(KERN_PROBES) | set(REFERENCE_KERN_PROBES)))
    reference_kerns = _design_kerns(references, probes) if references else {}

    rows: dict[str, dict] = {}
    over_cap: list[str] = []
    sign_hits = 0
    sign_total = 0
    coverage_misses: list[str] = []
    for probe in probes:
        ours_units = ours.kern_of(probe)
        if ours_units is None:
            continue
        row: dict[str, object] = {
            "ours_units": round(ours_units, 1),
            "ours_em": round(ours_units / ours.upem, 5),
            "ours": round(ours_units / ours.x_height, 5),
        }
        for design, values in reference_kerns.items():
            if probe in values:
                row[design] = round(values[probe], 5)
        rows[probe] = row
        if cap_units is not None and abs(ours_units) > cap_units + 0.5:
            over_cap.append(f"{probe}={ours_units:.0f}u")
        if probe in REFERENCE_KERN_PROBES:
            wanted = [values[probe] for values in reference_kerns.values()
                      if probe in values and abs(values[probe]) > 1e-9]
            if wanted:
                sign_total += 1
                sign = -1.0 if statistics.fmean(wanted) < 0 else 1.0
                if ours_units * sign > 0.0:
                    sign_hits += 1
                else:
                    coverage_misses.append(probe)
    report.kerns = rows

    applied = [abs(float(row["ours_units"])) for row in rows.values()]
    report.kern_summary = {
        "probes": len(rows),
        "kerned": sum(1 for row in rows.values() if row["ours_units"]),
        "max_abs_units": round(max(applied), 1) if applied else 0.0,
        "cap_units": None if cap_units is None else round(cap_units, 1),
        "coverage_hits": sign_hits,
        "coverage_measured": sign_total,
        "coverage_floor": KERN_COVERAGE_MIN,
        "coverage_misses": sorted(coverage_misses),
    }
    if over_cap:
        report.failures.append(
            f"§c kern above genome.kerning.max: {', '.join(over_cap)}")
    if sign_total and sign_hits < KERN_COVERAGE_MIN:
        report.failures.append(
            f"kern coverage: {sign_hits} of {sign_total} measured probe "
            f"pairs take a kern of the measured sign, floor "
            f"{KERN_COVERAGE_MIN} (missing {', '.join(sorted(coverage_misses))})")


def _full_extent_collisions(ours: ShapedFont, texts: Sequence[str],
                            report: SpacingReport, *, kern: bool) -> None:
    """Overlap over the pairs' whole ink, not only inside the spacing band."""
    overhangs = ours.overhangs()
    if overhangs:
        report.notes.append(
            "glyphs whose ink leaves their own advance (negative sidebearing, "
            "in x-heights): "
            + ", ".join(f"{char} ({left:+.3f}/{right:+.3f})"
                        for char, (left, right) in overhangs.items()))
    chars = sorted({char for text in texts for char in text if char != " "})
    gaps = ours.full_extent_pair_gaps(chars, kern=kern)
    hits = sorted((f"{a}|{b}", round(value, 5))
                  for (a, b), value in gaps.items() if value < 0.0)
    report.full_extent_collisions = [
        {"pair": pair, "gap": value} for pair, value in hits]
    if hits:
        worst = min(hits, key=lambda entry: entry[1])
        report.failures.append(
            f"§c collision outside the spacing band: {len(hits)} pair(s) "
            f"overlap over their full ink extent, worst {worst[0]} at "
            f"{worst[1]} x-heights")


#: Below this fraction of the spacing band carrying ink, a glyph's sidebearing
#: rests on very few rows of its own outline: ARCHITECTURE §9's blank-row rule
#: drops the empty rows and scales the target area by the ink-row fraction, so
#: the answer is honest but is averaged over a short sample and is the least
#: stable output of the engine.
LOW_INK_COVERAGE = 0.5


def _note_low_ink_glyphs(ours: ShapedFont, report: SpacingReport) -> None:
    """Flag glyphs spaced from only a slice of the band.

    ARCHITECTURE §9's blank-row rule integrates over the glyph's ink rows only
    and scales the target area with them, so a low-ink glyph is not starved —
    ``period`` reads 0.131 x-heights against a reference 0.143–0.175 — but its
    sidebearing is still decided by a dozen rows rather than sixty-four.
    Reported so a specimen reviewer knows which glyphs rest on the thinnest
    evidence.
    """
    low: list[str] = []
    for char in sorted(ours.characters):
        name = ours.cmap.get(ord(char))
        if name is None:
            continue
        left, _ = ours.profile(name)
        inked = sum(1 for value in left if math.isfinite(value))
        if 0 < inked < LOW_INK_COVERAGE * len(left):
            low.append(f"{char} ({inked}/{len(left)} rows)")
    if low:
        report.notes.append(
            "spaced from a slice of the band (ARCHITECTURE §9's blank-row "
            "rule integrates over ink rows only and scales the target area "
            "with them, so these are honest but rest on few rows): "
            + ", ".join(low))


def _structural(ours: ShapedFont, report: SpacingReport,
                stem: float | None) -> dict:
    """§c's five measured structural bands, each a hard kern-off gate."""
    out: dict[str, object] = {}
    gaps: dict[str, float] = {}
    for left, right in (("n", "n"), ("n", "o"), ("o", "n"), ("o", "o")):
        if not (ours.has_char(left) and ours.has_char(right)):
            continue
        pair = ours.pair_gaps(left + right)
        entry = pair.get((left, right))
        if entry is not None:
            gaps[left + right] = entry.gap_units
            out[f"{left}{right}_gap_units"] = round(entry.gap_units, 2)
            out[f"{left}{right}_gap"] = round(entry.gap, 5)

    measured: dict[str, float] = {}
    n_sides = ours.sidebearings("n") if ours.has_char("n") else None
    o_sides = ours.sidebearings("o") if ours.has_char("o") else None
    if n_sides is not None and stem:
        # both of n's sides are stems; §c's ratio is per side
        for label, value in (("lsb", n_sides[0]), ("rsb", n_sides[1])):
            out[f"n_{label}_over_stem"] = round(
                value * ours.x_height / stem, 4)
        measured["n_sidebearing_over_stem"] = statistics.fmean(
            (n_sides[0], n_sides[1])) * ours.x_height / stem
    if n_sides is not None and o_sides is not None and n_sides[0]:
        measured["o_lsb_over_n_lsb"] = o_sides[0] / n_sides[0]
    if "nn" in gaps and gaps["nn"]:
        measured["nn_gap_over_xheight"] = gaps["nn"] / ours.x_height
        if "no" in gaps:
            measured["no_over_nn"] = gaps["no"] / gaps["nn"]
        if "on" in gaps:
            out["on_over_nn"] = round(gaps["on"] / gaps["nn"], 4)
        if "oo" in gaps:
            measured["oo_over_nn"] = gaps["oo"] / gaps["nn"]

    for name, value in measured.items():
        low, high = STRUCTURAL_BANDS[name]
        out[name] = round(value, 4)
        if not (low <= value <= high):
            report.failures.append(
                f"§c structural band {name} = {value:.4f} outside "
                f"[{low}, {high}]")
    missing = [name for name in STRUCTURAL_BANDS if name not in measured]
    if missing:
        report.notes.append(
            f"structural bands not measurable on this glyph set: "
            f"{', '.join(sorted(missing))}")
    return out


# ---------------------------------------------------------------------------
# reporting
# ---------------------------------------------------------------------------

def markdown(report: SpacingReport) -> str:
    """The human-readable §c sheet."""
    tier = ("kerned" if report.kerned else "kern-off")
    lines = [f"# Spacing (TEST-PLAN §c, {tier}) — {report.genome} / "
             f"{report.renderer}", ""]
    lines.append(f"References: {', '.join(report.references) or 'none'}")
    lines.append("")

    lines.append("## Corpus coverage")
    lines.append("")
    lines.append("| string | kept / total | shaped as |")
    lines.append("|---|---|---|")
    for entry in report.coverage:
        lines.append(f"| `{entry['text']}` | {entry['kept']}/"
                     f"{entry['characters']} ({entry['coverage']:.0%}) | "
                     f"`{entry['filtered']}` |")
    lines.append("")

    if report.deviation:
        lines.append("## Pair-gap deviation vs the best-matching design")
        lines.append("")
        gates = report.gates
        lines.append(f"| metric | measured | gate ({'kerned' if report.kerned else 'no kern'}) | target |")
        lines.append("|---|---|---|---|")
        lines.append(f"| mean | {report.deviation['mean']} | "
                     f"{gates['mean']} | {TARGETS['mean']} |")
        lines.append(f"| max | {report.deviation['max']} "
                     f"(`{report.deviation['worst_pair']}`) | "
                     f"{gates['max']} | {TARGETS['max']} |")
        lines.append(f"| median | {report.deviation['median']} | — | — |")
        lines.append(f"| pairs compared | {report.deviation['n_pairs']} "
                     f"| — | — |")
        lines.append("")

    if report.sidebearings.get("mean_abs_deviation") is not None:
        lines.append("## Sidebearing check (`lsb + rsb` vs the class means)")
        lines.append("")
        lines.append(f"mean abs deviation "
                     f"{report.sidebearings['mean_abs_deviation']} "
                     f"(gate {SIDEBEARING_GATE}), max "
                     f"{report.sidebearings['max_abs_deviation']}")
        lines.append("")
        lines.append("| glyph | ours lsb | ours rsb | ours sum | "
                     + " | ".join(report.designs) + " | dev |")
        lines.append("|---|---|---|---|" + "---|" * (len(report.designs) + 1))
        for char, row in report.sidebearings["glyphs"].items():
            cells = [f"{row['lsb']:.4f}", f"{row['rsb']:.4f}",
                     f"{row['ours']:.4f}"]
            for design in report.designs:
                value = row.get(design)
                cells.append("—" if value is None else f"{value:.4f}")
            cells.append("—" if row.get("deviation") is None
                         else f"{row['deviation']:.4f}")
            lines.append(f"| {char} | " + " | ".join(cells) + " |")
        lines.append("")

    if report.kerns:
        summary = report.kern_summary
        lines.append("## Kerns applied, ours vs the reference designs")
        lines.append("")
        lines.append(f"{summary.get('kerned', 0)} of {summary.get('probes', 0)} "
                     f"probe pairs take a kern; largest "
                     f"{summary.get('max_abs_units')} units against a cap of "
                     f"{summary.get('cap_units')}.  Coverage sanity: "
                     f"{summary.get('coverage_hits')} of "
                     f"{summary.get('coverage_measured')} measured probe pairs "
                     f"kern in the measured direction (floor "
                     f"{summary.get('coverage_floor')}).")
        lines.append("")
        header = ["pair", "ours (units)", "ours (em)", "ours (xh)"] + \
            list(report.designs)
        lines.append("| " + " | ".join(header) + " |")
        lines.append("|" + "---|" * len(header))
        for probe in sorted(report.kerns):
            row = report.kerns[probe]
            cells = [f"`{probe}`", f"{row['ours_units']}",
                     f"{row['ours_em']:.4f}", f"{row['ours']:.4f}"]
            for design in report.designs:
                value = row.get(design)
                cells.append("—" if value is None else f"{value:.4f}")
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")

    if report.full_extent_collisions:
        lines.append("## Collisions outside the spacing band")
        lines.append("")
        lines.append("§c's pair gap is measured inside the spacing band; these "
                     "pairs overlap over their **full** ink extent, which the "
                     "band cannot see.")
        lines.append("")
        lines.append("| pair | full-extent gap (xh) |")
        lines.append("|---|---|")
        for entry in sorted(report.full_extent_collisions,
                            key=lambda e: e["gap"]):
            lines.append(f"| `{entry['pair']}` | {entry['gap']:.4f} |")
        lines.append("")

    lines.append("## Structural bands (refdata §5, hard kern-off gates)")
    lines.append("")
    lines.append("| band | measured | required |")
    lines.append("|---|---|---|")
    for name, (low, high) in STRUCTURAL_BANDS.items():
        value = report.structural.get(name)
        lines.append(f"| {name} | {'—' if value is None else value} | "
                     f"[{low}, {high}] |")
    lines.append("")

    if report.population:
        summary = report.population
        lines.append("## Population band (EVALUATION-POPULATION §2.3)")
        lines.append("")
        lines.append(
            f"Each pair's gap against the range the **wide population** sets "
            f"that pair over ({summary.get('n_faces') or '?'} faces, "
            f"`{summary.get('source')}`, {summary.get('tier')}).  This is "
            f"evidence, not a gate: §c's thresholds still come from the "
            f"three-face fit set above, and re-cutting them over the "
            f"population is its own recorded decision (TEST-PLAN §0).")
        lines.append("")
        lines.append(
            "The reading is **two-sided and both sides are findings**: inside "
            "p05–p95 is a pair set the way real faces set it, below the range "
            "is tighter than *every* face in the population, above it is "
            "looser than every face.  The two are opposite defects with "
            "opposite fixes, so they are never added together.")
        lines.append("")
        lines.append("| pairs compared | in band | below (tighter) | "
                     "above (looser) | no population row |")
        lines.append("|---|---|---|---|---|")
        lines.append(f"| {summary.get('pairs_compared')} | "
                     f"{summary.get('pairs_in_band')} | "
                     f"{summary.get('pairs_below_band')} | "
                     f"{summary.get('pairs_above_band')} | "
                     f"{summary.get('pairs_unbanded')} |")
        lines.append("")
        extremes: list[str] = []
        if "tightest_pair" in summary:
            extremes.append(f"tightest `{summary['tightest_pair']}`")
        if "loosest_pair" in summary:
            extremes.append(f"loosest `{summary['loosest_pair']}`")
        if extremes:
            lines.append("Furthest outside: " + ", ".join(extremes) + ".")
            lines.append("")

    lines.append("## Per-pair gaps")
    lines.append("")
    banded = any("population" in row for row in report.pairs.values())
    header = ["pair", "ours"] + list(report.designs) + \
        ["best", "deviation"]
    if banded:
        header += ["population (p05–p95)", "side"]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("|" + "---|" * len(header))
    for key in sorted(report.pairs,
                      key=lambda k: -report.pairs[k].get("deviation", -1.0)):
        row = report.pairs[key]
        cells = [f"`{key}`", f"{row['ours']:.4f}"]
        for design in report.designs:
            value = row.get(design)
            cells.append("—" if value is None else f"{value:.4f}")
        cells.append(str(row.get("best", "—")))
        cells.append("—" if row.get("deviation") is None
                     else f"{row['deviation']:.4f}")
        if banded:
            band = row.get("population")
            cells.append("—" if band is None
                         else f"{band[0]:.4f}–{band[1]:.4f}")
            side = row.get("population_side")
            # a side is named on both sides of the range: which one it is is
            # the finding (see the section above)
            cells.append({"in": "in", "below": "**tighter**",
                          "above": "**looser**"}.get(side, "—"))
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")

    if report.notes:
        lines.append("## Notes")
        lines.append("")
        lines.extend(f"- {note}" for note in report.notes)
        lines.append("")
    lines.append("## Verdict")
    lines.append("")
    if report.passed:
        lines.append(f"**PASS** — every §c gate at the "
                     f"{'kerned' if report.kerned else 'kern-off'} tier "
                     f"holds.")
    else:
        lines.extend(f"- FAIL {failure}" for failure in report.failures)
    return "\n".join(lines) + "\n"
