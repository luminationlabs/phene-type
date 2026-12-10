"""Tier 2 — a renderer/genome pair's ink against the population's ink
(EVALUATION-POPULATION §2.3).

The question this module asks is *not* "does our o overlap the best-matching
of three faces" (TEST-PLAN §a) but "how does this pair's ink sit inside the
envelope of how real faces draw the same letter".  The instrument is a
**consensus map**: every face in the population rasterised at matched
x-height and aligned exactly as §a aligns — the font's *own* x-height sets the
scale, baselines share a row, each glyph's ink bounding box starts at column 0
— then averaged, so each pixel carries the *fraction of faces that put ink
there*.  The map is the population's ink distribution for that letter, and it
is a soft mask, which is what :func:`~phene_type.evaluate.shape.soft_iou`
already takes.

Three numbers come out of it, and BOUNDARIES §2.6 decides which of them may
carry a verdict:

``soft_iou``
    our ink against the map.  A face that draws the letter the way the
    population's centre of mass draws it scores high; the ceiling is well
    under 1.0 for everyone, because no single face is the average of 70, which
    is exactly why the tolerance is the population's own disagreement
    (:func:`load_band`, ``refdata/wide/population-band.json``) rather than a
    number somebody chose.
``inside`` / ``missed``
    envelope membership.  ``inside`` is the share of **our** ink that lands
    where at least :data:`DEFAULT_ENVELOPE_FRACTION` of the faces put ink —
    ink outside it is ink nobody else draws.  ``missed`` is the
    consensus-weighted share of the **high-consensus** ink (at least
    :data:`DEFAULT_CONSENSUS_FRACTION` of faces agree) that we do not cover —
    ink almost everybody draws and we do not.  The two fail differently: a
    stem one unit too thick moves ``inside``, a missing spur moves ``missed``.
``fit``
    per-face soft IoU.  This is a **fit test**, not a population score, and
    the module will only compute it for faces the caller names
    (``fit_target=``).  BOUNDARIES §2.6: a small reference set "is a fit
    target for genomes derived from it, not the engine's quality bar", so a
    per-face number that appeared without being asked for would be the very
    thing the charter forbids.

The class reading, reported beside it and never instead of it
------------------------------------------------------------
A glyph's ink folds every quantity the letter states, and some of those
quantities are **FREE** in the population — the ledger's word for a row whose
faces do not agree because the answer is a house's to choose (J's hook depth,
eta² 0.30 across the classes).  A genome that lands on its
own class's mean on such a row is doing what the ledger asked of it, and the
whole-population map — an average over four classes at once — then scores it
as missing the population's centre.  So :func:`evaluate` takes a
``style_class`` and, when it is given, computes **a second reading of every
glyph over that class's faces alone**: its own consensus map, its own envelope
membership and its own leave-one-out band
(:data:`POPULATION_BAND_CLASS_PATH`).

Three rules keep that from becoming a second bar, and they are the whole
design (EVALUATION-POPULATION §4.5):

1. **The whole-population reading is never replaced or altered.**  Every
   existing key keeps its existing value; the class reading is an added
   ``class`` block per glyph and ``class_*`` keys in the summary.  BOUNDARIES
   §2 rule 6 makes the population the bar, and a house cannot widen its own
   exam by declaring a class.
2. **It is reported for every glyph, not for a chosen few.**  Tier 2 scores
   ink, and ink does not come apart into FREE and INVARIANT quantities the way
   tier 1's rows do, so there is no honest per-glyph rule for *when* the class
   map applies; a reading offered on some glyphs and withheld on others would
   be a chosen subset in all but name.
3. **A glyph is a finding only when it misses BOTH.**  Below the population's
   p05 *and* below its own class's p05 is a letter neither the population nor
   the family it claims would own.  Below the population's p05 while inside
   the class's is recorded as ``class-explained`` — a genome choice, reported,
   not
   a defect.  This gates nothing today: the ratchet
   (``tools/record_population_gates.py``) reads the population columns and
   only those.

The class band is **thin** wherever the class is small (:data:`THIN_CLASS_N`),
and every class row says so.

The population is the wide corpus (``refdata/wide/``), never the three narrow
references ``evaluate/specimen.py`` loads — those are §a's fit set.  **Which
faces those are is declared in ``refdata/fonts.yaml``** and read from there by
:func:`load_population`; the directory listing is
not the membership, and neither is ``faces.json``, which is a generated,
gitignored cache of the manifest's tag columns.  A face that is absent simply drops out: BOUNDARIES §3 keeps every
font binary out of version control, so an installed copy of PheneType has no
population at all and a report over zero faces has to be honest rather than
empty.  What an incomplete tree *costs* is ``phene-type fonts check``'s
question, reported there once, rather than a warning every scoring run repeats.

Resolution
----------
Population work rasterises *n + 1* glyphs where §a rasterises two, so the
default x-height here is :data:`DEFAULT_CONSENSUS_PX`, not TEST-PLAN §0's 512.
Averaging seventy-five faces destroys sub-pixel detail long before the raster
does, and the two resolutions were compared before the default was set: over
``a o m O s`` the leave-one-out band's median moves by 0.002 to 0.003 between
256 px and 512 px, against a p05–p95 width of 0.20 to 0.32.  The choice is
worth a quarter of the cost and cannot change a verdict.  Pass
``x_height_px=512`` to re-check.
"""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np

from phene_type.evaluate.raster import (
    DEFAULT_SUPERSAMPLE,
    GlyphShape,
    Raster,
    load_font,
    rasterize_shape,
)
from phene_type.evaluate.shape import soft_iou
from phene_type.model.description import class_of

__all__ = [
    "ConsensusMap",
    "DEFAULT_CONSENSUS_FRACTION",
    "DEFAULT_CONSENSUS_PX",
    "DEFAULT_ENVELOPE_FRACTION",
    "EnvelopeReport",
    "MIN_CLASS_FACES",
    "POPULATION_BAND_CLASS_PATH",
    "POPULATION_BAND_PATH",
    "THIN_CLASS_N",
    "WIDE_DIR",
    "class_population",
    "consensus_map",
    "consensus_from_shapes",
    "envelope_membership",
    "evaluate",
    "face_classes",
    "load_band",
    "load_class_band",
    "load_population",
    "markdown",
    "stack_rasters",
]

#: x-height in pixels for population work.  See the module docstring: this is
#: deliberately below TEST-PLAN §0's 512 because the cost is per *face*.
DEFAULT_CONSENSUS_PX = 256
#: "at least this fraction of faces put ink here" — the envelope's edge.  Half
#: the population is the weakest claim worth making: below it the "envelope"
#: would include ink a minority draws.
DEFAULT_ENVELOPE_FRACTION = 0.5
#: "almost everybody draws this" — the ink a pair is expected not to miss.
DEFAULT_CONSENSUS_FRACTION = 0.75

#: The population lives here, and only here (EVALUATION-POPULATION §2.1).
WIDE_DIR = Path("refdata/wide")
#: Where ``tools/measure_population_band.py`` writes the tolerance.
POPULATION_BAND_PATH = WIDE_DIR / "population-band.json"
#: Where ``tools/measure_population_band.py --by-class`` writes the *class*
#: reading's tolerance (EVALUATION-POPULATION §4.5).  A second file rather
#: than a key inside the first, deliberately: the whole-population band is
#: what BOUNDARIES §2 rule 6 makes the bar, and a reading reported beside it
#: must not be able to move that file by a byte.
POPULATION_BAND_CLASS_PATH = WIDE_DIR / "population-band-classes.json"

#: Below this many faces a leave-one-out band's own p05 and p95 are **not
#: witnessed by any face inside them**: with linear-interpolated percentiles
#: over ``n`` samples, p05 falls below the second-smallest whenever
#: ``0.05 * (n - 1) < 1``, i.e. ``n < 21``, so the edge is an extrapolation
#: between the extreme face and its neighbour rather than a place five per
#: cent of the class actually reached.  It is a property of the percentile,
#: not a number anybody chose, and it is carried as ``thin`` on every class
#: row so a reader can never mistake a ten-face band for the population's.
THIN_CLASS_N = 21
#: The same floor ``tools/measure_population_band.py`` writes with: two faces
#: cannot state a disagreement distribution.
MIN_CLASS_FACES = 3


# ---------------------------------------------------------------------------
# the population
# ---------------------------------------------------------------------------

def load_population(directory: Path | str = WIDE_DIR, *,
                    only: Sequence[str] | None = None
                    ) -> list[tuple[str, object]]:
    """Open every face of the population that is present, sorted by key.

    **Membership comes from ``refdata/fonts.yaml``**, not from the directory
    listing.  The manifest's ``consensus`` set is
    every face with a ``refdata/wide`` file — the 75 — and the three faces
    measured out of ``refdata/`` are outside it, which is EVALUATION-POPULATION
    §2.1's rule that the narrow three are not the population.

    *directory* still says where the files are read from, so a caller can
    point the same membership at a sandboxed copy; only the basenames come
    from the manifest.  A face whose file is absent drops out, because
    BOUNDARIES §3 keeps every binary out of version control and an installed
    copy of PheneType has no population at all — a report over zero faces has
    to be honest rather than empty.  ``phene-type fonts check`` is where an
    incomplete tree is *reported*; scoring degrades rather than raising.

    ``only`` restricts the load to the named keys (a §2.1 subset), in which
    case a key the manifest has never heard of is an error rather than a
    silent empty result: a subset is a stated rule, and a typo in it must not
    read as "that face was absent".
    """
    from phene_type import fonts as fonts_manifest

    directory = Path(directory)
    try:
        manifest = fonts_manifest.load_manifest()
    except FileNotFoundError:
        return []
    entries = manifest.select(list(only) if only is not None else None)
    out: list[tuple[str, object]] = []
    for entry in sorted(entries, key=lambda e: e.key):
        if not entry.in_wide:
            continue
        path = directory / entry.filename
        if not path.exists():
            continue
        try:
            out.append((entry.key, load_font(path, label=entry.key)))
        except Exception:              # pragma: no cover - a damaged local file
            continue
    return out


def face_classes(directory: Path | str = WIDE_DIR) -> dict[str, str]:
    """Each face key's CLASS, derived from its two axes in *directory*.

    ``faces.json`` beside the fonts: a generated, gitignored cache of
    ``refdata/fonts.yaml``'s ``serif:`` / ``style:`` columns, written by
    :func:`phene_type.model.population.write_face_index`.  The parameter is
    what makes this readable over a sandboxed copy of the corpus, which is why
    it reads the index next to the files rather than the manifest.

    NO FACE DECLARES A CLASS: the manifest carries the two axes and the class is crossed here, by
    :func:`~phene_type.model.description.class_of` — the same function a
    genome's own class comes from, so "the genome's class" and "the face's
    class" are one vocabulary across both tiers (tier 1 reads a BANDED row's
    band through the same key, ``skeleton_eval._band``).  A face missing
    either axis drops out; an absent index is an empty mapping, because
    BOUNDARIES §3 means a clean install has no population at all.
    """
    index_path = Path(directory) / "faces.json"
    if not index_path.is_file():
        return {}
    index: Mapping[str, Mapping[str, object]] = json.loads(
        index_path.read_text(encoding="utf-8"))
    return {key: class_of(bool(entry["serif"]), str(entry["style"]))
            for key, entry in sorted(index.items())
            if "serif" in entry and entry.get("style")}


def class_population(faces: Sequence[tuple[str, object]], style_class: str, *,
                     classes: Mapping[str, str] | None = None,
                     directory: Path | str = WIDE_DIR
                     ) -> list[tuple[str, object]]:
    """The faces of ``style_class``, in the order ``faces`` carries them.

    A *subset of the population by a stated rule* — "the class the genome
    declares" — which is what EVALUATION-POPULATION §2.1 allows and what
    ``tools/select_subset.py`` exists for when the rule is a clustering.  No
    face is chosen here by anyone's preference: membership is the wide
    corpus's own two axes.
    """
    if not style_class:
        return []
    table = dict(classes) if classes is not None else face_classes(directory)
    return [(label, font) for label, font in faces
            if table.get(label) == style_class]


# ---------------------------------------------------------------------------
# the consensus map
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ConsensusMap:
    """Per-pixel fraction of the population that puts ink there.

    ``coverage`` is ``(height, width)`` in ``[0, 1]``, row 0 at the top and
    column 0 at the shared ink-left edge, i.e. the same frame a
    :class:`~phene_type.evaluate.raster.Raster` uses, so the two superimpose by
    integer padding alone.  ``faces`` names the faces that contributed, in
    load order, which is the provenance half of BOUNDARIES §3 — the map itself
    is an aggregate over them and carries no face's own values.
    """

    glyph: str
    coverage: np.ndarray
    baseline_row: int
    x_height_px: float
    faces: tuple[str, ...]

    @property
    def n_faces(self) -> int:
        return len(self.faces)

    @property
    def height(self) -> int:
        return int(self.coverage.shape[0])

    @property
    def width(self) -> int:
        return int(self.coverage.shape[1])

    def mask(self, fraction: float) -> np.ndarray:
        """Where at least ``fraction`` of the faces put ink."""
        return self.coverage >= fraction


def stack_rasters(rasters: Sequence[Raster]) -> tuple[np.ndarray, int]:
    """Pad every raster onto one canvas; return ``(n, H, W)`` and the baseline row.

    The N-way generalization of
    :func:`~phene_type.evaluate.shape.aligned_coverage`, and for ``N == 2`` it
    produces exactly what that function does (``tests/test_envelope.py`` holds
    the two together).  No resampling happens — every raster already has its
    ink-left edge at column 0 and an integral baseline row — so the stack
    introduces no interpolation error of its own.
    """
    if not rasters:
        raise ValueError("a consensus map needs at least one raster")
    above = max(r.baseline_row for r in rasters)
    below = max(r.height - r.baseline_row for r in rasters)
    width = max(r.width for r in rasters)
    stack = np.zeros((len(rasters), above + below, width), dtype=np.float64)
    for i, raster in enumerate(rasters):
        top = above - raster.baseline_row
        stack[i, top:top + raster.height, :raster.width] = raster.coverage
    return stack, above


def consensus_from_shapes(glyph: str, shapes: Sequence[GlyphShape], *,
                          labels: Sequence[str] | None = None,
                          x_height_px: float = DEFAULT_CONSENSUS_PX,
                          supersample: int = DEFAULT_SUPERSAMPLE
                          ) -> ConsensusMap:
    """Average already-extracted shapes into a consensus map.

    The half of :func:`consensus_map` that needs no font files, so a synthetic
    population can exercise it and so
    ``tools/measure_population_band.py`` can rasterise each face once and reuse
    the stack for every leave-one-out map.
    """
    if not shapes:
        raise ValueError(f"{glyph}: a consensus map needs at least one face")
    if labels is None:
        labels = [shape.source or shape.name for shape in shapes]
    if len(labels) != len(shapes):
        raise ValueError("labels and shapes disagree in length")
    stack, baseline = stack_rasters([
        rasterize_shape(shape, x_height_px=x_height_px, supersample=supersample)
        for shape in shapes])
    return ConsensusMap(glyph=glyph, coverage=stack.mean(axis=0),
                        baseline_row=baseline, x_height_px=float(x_height_px),
                        faces=tuple(labels))


def consensus_map(glyph: str, faces: Sequence[tuple[str, object]], *,
                  x_height_px: float = DEFAULT_CONSENSUS_PX,
                  supersample: int = DEFAULT_SUPERSAMPLE) -> ConsensusMap:
    """The population's ink distribution for one letter (§2.3).

    ``faces`` are ``(label, font)`` pairs as :func:`load_population` returns
    them; a face with no glyph for ``glyph`` drops out and is simply not in
    ``ConsensusMap.faces``, so ``n_faces`` is always the number that actually
    voted rather than the number that was offered.
    """
    shapes: list[GlyphShape] = []
    labels: list[str] = []
    for label, font in faces:
        try:
            shapes.append(font.shape(glyph))       # type: ignore[attr-defined]
        except KeyError:                            # face lacks this character
            continue
        labels.append(label)
    return consensus_from_shapes(glyph, shapes, labels=labels,
                                 x_height_px=x_height_px,
                                 supersample=supersample)


# ---------------------------------------------------------------------------
# the scores
# ---------------------------------------------------------------------------

def _superimpose(ours: Raster, cmap: ConsensusMap) -> tuple[np.ndarray, np.ndarray]:
    """Pad our raster and the map onto one canvas, baselines and x = 0 shared."""
    above = max(ours.baseline_row, cmap.baseline_row)
    below = max(ours.height - ours.baseline_row, cmap.height - cmap.baseline_row)
    width = max(ours.width, cmap.width)
    out: list[np.ndarray] = []
    for coverage, baseline in ((ours.coverage, ours.baseline_row),
                               (cmap.coverage, cmap.baseline_row)):
        canvas = np.zeros((above + below, width), dtype=np.float64)
        top = above - baseline
        canvas[top:top + coverage.shape[0], :coverage.shape[1]] = coverage
        out.append(canvas)
    return out[0], out[1]


def envelope_membership(ours: np.ndarray, consensus: np.ndarray, *,
                        envelope_fraction: float = DEFAULT_ENVELOPE_FRACTION,
                        consensus_fraction: float = DEFAULT_CONSENSUS_FRACTION
                        ) -> tuple[float, float]:
    """``(inside, missed)`` for one glyph, both in ``[0, 1]`` (§2.3).

    ``inside`` weights by *our* ink, because the question is what share of what
    we drew the population also draws.  ``missed`` weights by the *consensus
    value*, because the question is what share of the ink the population agrees
    on we failed to draw, and a pixel 95% of faces ink is more of a miss than
    one exactly at the threshold.  Both are 0.0 when their denominator is
    empty — no ink of ours to place, or no high-consensus ink to miss — and
    the caller is expected to read ``n_faces`` before reading a zero.
    """
    if ours.shape != consensus.shape:
        raise ValueError(f"raster shapes differ: {ours.shape} vs "
                         f"{consensus.shape}")
    ink = float(ours.sum())
    inside = 0.0
    if ink > 0.0:
        inside = float(ours[consensus >= envelope_fraction].sum()) / ink

    core = np.where(consensus >= consensus_fraction, consensus, 0.0)
    weight = float(core.sum())
    missed = 0.0
    if weight > 0.0:
        missed = float((core * (1.0 - np.clip(ours, 0.0, 1.0))).sum()) / weight
    return inside, missed


def load_band(path: Path | str = POPULATION_BAND_PATH) -> dict:
    """The population's own disagreement, or ``{}`` when it has not been measured.

    Written by ``tools/measure_population_band.py``.  Aggregates only, per
    BOUNDARIES §3: per glyph an ``n``, a median and the 5th/95th percentiles of
    the leave-one-out soft-IoU distribution, never a face's row.
    """
    path = Path(path)
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_class_band(style_class: str,
                    path: Path | str = POPULATION_BAND_CLASS_PATH) -> dict:
    """One class's leave-one-out band, in :func:`load_band`'s own shape.

    ``{}`` when the artifact is absent or says nothing about this class, so a
    caller that asks for a class the population does not carry gets the same
    "no band" the whole-population reading gets on a clean install — never a
    silent fallback to the population's band, which would be the class
    reading claiming a tolerance it did not measure.
    """
    blob = load_band(path)
    entry = (blob.get("classes") or {}).get(style_class)
    return dict(entry) if isinstance(entry, dict) else {}


# ---------------------------------------------------------------------------
# the report
# ---------------------------------------------------------------------------

@dataclass
class EnvelopeReport:
    """One renderer/genome pair scored against the population's ink.

    Never "the engine's" score (EVALUATION-POPULATION §2.4): ``genome`` and
    ``renderer`` are carried on the report precisely so that no number in it
    can be quoted without the pair that produced it.
    """

    genome: str
    renderer: str
    population: tuple[str, ...]
    x_height_px: float
    envelope_fraction: float
    consensus_fraction: float
    glyphs: dict = field(default_factory=dict)
    summary: dict = field(default_factory=dict)
    fit: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    #: The genome's declared class, when the caller asked for the second
    #: reading; ``""`` asks for the population reading alone.
    style_class: str = ""
    #: The faces of that class, a subset of ``population`` by the wide
    #: corpus's own class column (:func:`class_population`).
    class_faces: tuple = ()

    @property
    def n_faces(self) -> int:
        return len(self.population)

    @property
    def n_class_faces(self) -> int:
        return len(self.class_faces)

    def to_json(self) -> str:
        body = {
            "genome": self.genome,
            "renderer": self.renderer,
            "population": {"n_faces": len(self.population),
                           "faces": list(self.population),
                           "source": str(WIDE_DIR / "faces.json")},
            "parameters": {
                "x_height_px": self.x_height_px,
                "envelope_fraction": self.envelope_fraction,
                "consensus_fraction": self.consensus_fraction,
            },
            "glyphs": self.glyphs,
            "summary": self.summary,
            "fit_test": self.fit,
            "notes": self.notes,
        }
        if self.style_class:
            # Reported BESIDE the population, in its own block, so that no
            # reader and no tool can take a class number for the population's
            # (EVALUATION-POPULATION §4.5).
            body["class_reading"] = {
                "class": self.style_class,
                "n_faces": len(self.class_faces),
                "faces": list(self.class_faces),
                "thin": len(self.class_faces) < THIN_CLASS_N,
                "source": str(WIDE_DIR / "faces.json"),
                "band": str(POPULATION_BAND_CLASS_PATH),
                "gates": "nothing — report-only (EVALUATION-POPULATION §4.5)",
            }
        return json.dumps(body, indent=2, sort_keys=True) + "\n"


def _character(name: str, glyph) -> str | None:
    """The character a resolved glyph stands for, or ``None`` if it is a word.

    A reference face is keyed by codepoint and a corpus glyph's name is not
    always one (``period``, ``comma``, ``space``), so go through the codepoint
    exactly as ``gates.evaluate`` does.
    """
    codepoint = getattr(glyph, "codepoint", None)
    if codepoint is not None:
        return chr(codepoint)
    return name if len(name) == 1 else None


def evaluate(result, faces: Sequence[tuple[str, object]], *,
             glyphs: Sequence[str] | None = None,
             x_height_px: float = DEFAULT_CONSENSUS_PX,
             supersample: int = DEFAULT_SUPERSAMPLE,
             envelope_fraction: float = DEFAULT_ENVELOPE_FRACTION,
             consensus_fraction: float = DEFAULT_CONSENSUS_FRACTION,
             band: Mapping | Path | str | None = None,
             fit_target: Sequence[str] | None = None,
             style_class: str = "",
             class_band: Mapping | Path | str | None = None,
             classes: Mapping[str, str] | None = None) -> EnvelopeReport:
    """Score a build's ink against the population's ink envelope (§2.3).

    ``result`` is a :class:`~phene_type.build.driver.BuildResult` — the
    rendered outlines are what the OTF's charstrings are built from, the same
    stage ``gates.evaluate`` measures, so the two tiers describe one artifact.
    ``faces`` are ``(label, font)`` pairs from :func:`load_population`; with an
    empty population the report carries no glyph rows and says so in
    ``notes``, because BOUNDARIES §3 means an installed copy has no fonts.

    ``band`` compares each glyph against the population's own disagreement — a
    mapping already loaded, or a path to read (:func:`load_band`).  A pair
    whose soft IoU falls inside ``[p05, p95]`` draws that letter like a member
    of the population; that sentence, not a threshold anybody chose, is the
    tolerance §2.3 replaces TEST-PLAN's calibration pairs with.  Read the two
    sides separately — ``summary["glyphs_below_band"]`` is the defect count,
    ``glyphs_above_band`` is not: the map is the population's *mean*, and a
    face drawn near the centre of the space agrees with a mean better than the
    members it was averaged from do.

    ``fit_target`` names the faces a genome declares as its target and is the
    **only** way a per-face IoU appears in the report — see the module
    docstring on why that door is deliberately narrow.

    ``style_class`` turns on the **class reading** (§4.5): the same three
    numbers computed a second time over the faces of that class alone, banded
    by ``class_band`` (a mapping in :func:`load_band`'s shape, or a path read
    through :func:`load_class_band`).  It adds a ``class`` block to every
    glyph row and ``class_*`` keys to the summary, and it changes **no**
    existing value: the population columns are what BOUNDARIES §2 rule 6 makes
    the bar and what the ratchet reads.  ``classes`` overrides the face →
    class mapping (default: ``faces.json``'s own column).
    """
    report = EnvelopeReport(
        genome=getattr(result, "genome_name", "") or "",
        renderer=getattr(result, "renderer_name", "") or "",
        population=tuple(label for label, _ in faces),
        x_height_px=float(x_height_px),
        envelope_fraction=float(envelope_fraction),
        consensus_fraction=float(consensus_fraction),
    )
    if not faces:
        report.notes.append(
            "no wide reference face present under refdata/wide/ — tier 2 needs "
            "the population, which BOUNDARIES §3 keeps out of version control "
            "(fetch it with tools/fetch_fonts.py)")
        return report

    if isinstance(band, (str, Path)):
        band = load_band(band)
    band_glyphs: Mapping = (band or {}).get("glyphs", {}) if band else {}

    # --- the class reading (§4.5), beside the population's and never in
    # place of it.  An empty `style_class`, or a class the population does
    # not carry, adds nothing and alters no existing value.
    kin: list[tuple[str, object]] = []
    class_band_glyphs: Mapping = {}
    if style_class:
        kin = class_population(faces, style_class, classes=classes)
        report.style_class = style_class
        report.class_faces = tuple(label for label, _ in kin)
        if len(kin) < MIN_CLASS_FACES:
            report.notes.append(
                f"class reading skipped: the population carries "
                f"{len(kin)} face(s) of class {style_class!r}, under the "
                f"{MIN_CLASS_FACES}-face floor a disagreement distribution "
                f"needs (tools/measure_population_band.py)")
            kin = []
        else:
            if isinstance(class_band, (str, Path)):
                class_band = load_class_band(style_class, class_band)
            class_band_glyphs = ((class_band or {}).get("glyphs", {})
                                 if class_band else {})
            if len(kin) < THIN_CLASS_N:
                report.notes.append(
                    f"class {style_class}: n = {len(kin)}, a THIN band — "
                    f"under {THIN_CLASS_N} faces the leave-one-out p05/p95 "
                    f"are interpolated past the extreme face rather than "
                    f"witnessed by one, so the class column describes the "
                    f"class's spread and does not bound it")

    names = [name for name in sorted(result.resolved)
             if result.outlines.get(name)] if glyphs is None else list(glyphs)
    targets = tuple(fit_target or ())
    unknown = [t for t in targets if t not in report.population]
    if unknown:
        raise KeyError(f"fit_target names face(s) not in the population: "
                       f"{', '.join(sorted(unknown))}")

    ious: list[float] = []
    for name in names:
        glyph = result.resolved[name]
        character = _character(name, glyph)
        if character is None:
            continue
        shape = GlyphShape(name=name, contours=tuple(result.outlines[name]),
                           x_height=glyph.frame.x_height, upem=glyph.frame.upm,
                           source="phene-type")
        cmap = consensus_map(character, faces, x_height_px=x_height_px,
                             supersample=supersample)
        if cmap.n_faces == 0:            # pragma: no cover - a-z is universal
            report.notes.append(f"{name}: no face in the population draws it")
            continue
        ours = rasterize_shape(shape, x_height_px=x_height_px,
                               supersample=supersample)
        mine, theirs = _superimpose(ours, cmap)
        iou = soft_iou(mine, theirs)
        inside, missed = envelope_membership(
            mine, theirs, envelope_fraction=envelope_fraction,
            consensus_fraction=consensus_fraction)
        row: dict[str, object] = {
            "n_faces": cmap.n_faces,
            "soft_iou": round(iou, 4),
            "inside_envelope": round(inside, 4),
            "missed_consensus": round(missed, 4),
        }
        entry = band_glyphs.get(character)
        if entry:
            low, high = float(entry["p05"]), float(entry["p95"])
            row["band"] = [round(low, 4), round(high, 4)]
            row["band_median"] = round(float(entry["median"]), 4)
            row["in_band"] = bool(low <= iou <= high)
        if kin:
            row["class"] = _class_row(
                ours, character, kin, style_class,
                band_entry=class_band_glyphs.get(character),
                population_row=row,
                x_height_px=x_height_px, supersample=supersample,
                envelope_fraction=envelope_fraction,
                consensus_fraction=consensus_fraction)
        if targets:
            row["fit"] = _fit_row(shape, character, faces, targets,
                                  x_height_px=x_height_px,
                                  supersample=supersample)
        report.glyphs[name] = row
        ious.append(iou)

    if ious:
        report.summary = {
            "n_glyphs": len(ious),
            "median_soft_iou": round(statistics.median(ious), 4),
            "min_soft_iou": round(min(ious), 4),
            "median_inside_envelope": round(statistics.median(
                [float(r["inside_envelope"]) for r in report.glyphs.values()]), 4),
            "median_missed_consensus": round(statistics.median(
                [float(r["missed_consensus"]) for r in report.glyphs.values()]), 4),
        }
        banded = [r for r in report.glyphs.values() if "in_band" in r]
        if banded:
            report.summary["glyphs_banded"] = len(banded)
            report.summary["glyphs_in_band"] = sum(
                1 for r in banded if r["in_band"])
            # split the outside, because the two sides mean opposite things:
            # below p05 is a letter the population would not own, above p95 is
            # a letter that agrees with the population's mean better than its
            # own members do (see `markdown`).
            report.summary["glyphs_below_band"] = sum(
                1 for r in banded
                if float(r["soft_iou"]) < float(r["band"][0]))
            report.summary["glyphs_above_band"] = sum(
                1 for r in banded
                if float(r["soft_iou"]) > float(r["band"][1]))
        _summarise_class(report)
    return report


def _class_row(ours: Raster, character: str,
               kin: Sequence[tuple[str, object]], style_class: str, *,
               band_entry: Mapping | None, population_row: Mapping,
               x_height_px: float, supersample: int,
               envelope_fraction: float, consensus_fraction: float) -> dict:
    """The same three numbers over one class's faces — §4.5's second reading.

    It is computed from a *second* consensus map, built over the class alone,
    and it never touches the row's population values.  ``verdict`` is the only
    place the two readings meet, and it is a label, not a score: a glyph below
    both bands is ``below-both`` (a finding), one below the population's while
    inside its class's is ``class-explained`` (a house choice, reported).
    """
    cmap = consensus_map(character, kin, x_height_px=x_height_px,
                         supersample=supersample)
    if cmap.n_faces < MIN_CLASS_FACES:   # this class barely draws the letter
        return {"class": style_class, "n_faces": cmap.n_faces,
                "note": f"under {MIN_CLASS_FACES} faces of this class draw it"}
    mine, theirs = _superimpose(ours, cmap)
    iou = soft_iou(mine, theirs)
    inside, missed = envelope_membership(
        mine, theirs, envelope_fraction=envelope_fraction,
        consensus_fraction=consensus_fraction)
    row: dict[str, object] = {
        "class": style_class,
        "n_faces": cmap.n_faces,
        "thin": bool(cmap.n_faces < THIN_CLASS_N),
        "soft_iou": round(iou, 4),
        "inside_envelope": round(inside, 4),
        "missed_consensus": round(missed, 4),
    }
    if band_entry:
        low, high = float(band_entry["p05"]), float(band_entry["p95"])
        row["band"] = [round(low, 4), round(high, 4)]
        row["band_median"] = round(float(band_entry["median"]), 4)
        row["in_band"] = bool(low <= iou <= high)
        below_class = iou < low
        pop_band = population_row.get("band")
        if pop_band is not None:
            below_population = (float(population_row["soft_iou"])
                                < float(pop_band[0]))
            if below_population and below_class:
                row["verdict"] = "below-both"
            elif below_population:
                row["verdict"] = "class-explained"
            elif below_class:
                row["verdict"] = "below-class-only"
            else:
                row["verdict"] = "in-band-somewhere"
    return row


def _summarise_class(report: EnvelopeReport) -> None:
    """The class reading's aggregates, all under ``class_`` keys.

    Separate keys rather than a parallel summary, so that a tool reading
    ``median_inside_envelope`` — the ratchet does — cannot pick up a class
    number by accident, and so that a diff of the summary shows exactly what
    §4.5 added.
    """
    rows = [r["class"] for r in report.glyphs.values()
            if isinstance(r.get("class"), dict)
            and "soft_iou" in r["class"]]
    if not rows:
        return
    report.summary["class"] = report.style_class
    report.summary["class_n_faces"] = report.n_class_faces
    report.summary["class_thin_band"] = bool(report.n_class_faces
                                             < THIN_CLASS_N)
    report.summary["class_n_glyphs"] = len(rows)
    report.summary["class_median_soft_iou"] = round(statistics.median(
        [float(r["soft_iou"]) for r in rows]), 4)
    report.summary["class_median_inside_envelope"] = round(statistics.median(
        [float(r["inside_envelope"]) for r in rows]), 4)
    report.summary["class_median_missed_consensus"] = round(statistics.median(
        [float(r["missed_consensus"]) for r in rows]), 4)
    banded = [r for r in rows if "in_band" in r]
    if banded:
        report.summary["class_glyphs_banded"] = len(banded)
        report.summary["class_glyphs_in_band"] = sum(
            1 for r in banded if r["in_band"])
        report.summary["class_glyphs_below_band"] = sum(
            1 for r in banded
            if float(r["soft_iou"]) < float(r["band"][0]))
        report.summary["class_glyphs_above_band"] = sum(
            1 for r in banded
            if float(r["soft_iou"]) > float(r["band"][1]))
    # §4.5's rule: a glyph is a finding only when it misses BOTH readings.
    verdicts = [str(r.get("verdict", "")) for r in rows]
    report.summary["glyphs_below_both"] = verdicts.count("below-both")
    report.summary["glyphs_class_explained"] = verdicts.count("class-explained")
    report.summary["below_both_glyphs"] = sorted(
        name for name, r in report.glyphs.items()
        if isinstance(r.get("class"), dict)
        and r["class"].get("verdict") == "below-both")
    report.summary["class_explained_glyphs"] = sorted(
        name for name, r in report.glyphs.items()
        if isinstance(r.get("class"), dict)
        and r["class"].get("verdict") == "class-explained")


def _fit_row(shape: GlyphShape, character: str,
             faces: Sequence[tuple[str, object]], targets: Sequence[str], *,
             x_height_px: float, supersample: int) -> dict:
    """Per-face soft IoU against the named target faces — a FIT TEST.

    Labelled at every level it appears (the key, the report field, the markdown
    heading) because BOUNDARIES §2.6 draws the line here: this number says how
    close a genome is to the face it was derived from, and it never says
    anything about the engine.
    """
    ours = rasterize_shape(shape, x_height_px=x_height_px,
                           supersample=supersample)
    fonts = dict(faces)
    out: dict[str, float] = {}
    for label in targets:
        try:
            other = fonts[label].shape(character)   # type: ignore[attr-defined]
        except KeyError:                # pragma: no cover - target lacks glyph
            continue
        theirs = rasterize_shape(other, x_height_px=x_height_px,
                                 supersample=supersample)
        canvas_a, canvas_b = _superimpose(
            ours, ConsensusMap(glyph=shape.name, coverage=theirs.coverage,
                               baseline_row=theirs.baseline_row,
                               x_height_px=float(x_height_px),
                               faces=(label,)))
        out[label] = round(soft_iou(canvas_a, canvas_b), 4)
    return out


def _class_section(report: EnvelopeReport) -> list[str]:
    """The class reading's own table — §4.5, reported beside and below.

    Its own section rather than four more columns on the population's table,
    for the reason the JSON keeps its own block: the two readings answer
    different questions and a reader must never have to work out which column
    the bar is.
    """
    rows = {name: row["class"] for name, row in report.glyphs.items()
            if isinstance(row.get("class"), dict)
            and "soft_iou" in row["class"]}
    if not rows:
        return []
    lines = ["## The class reading — REPORT-ONLY, beside the population's",
             ""]
    lines.append(
        f"The same three numbers over the **{report.n_class_faces} "
        f"{report.style_class}** faces of the population alone, with that "
        f"class's own leave-one-out band.  It gates nothing "
        f"(EVALUATION-POPULATION §4.5): the bar is the whole-population table "
        f"above, because BOUNDARIES §2 rule 6 makes the population the "
        f"evidence.  What it answers is the other half — a genome that lands "
        f"on its own class's mean on a FREE quantity is doing what the ledger "
        f"asked, and the population map cannot say so.")
    lines.append("")
    if report.n_class_faces < THIN_CLASS_N:
        lines.append(
            f"**This band is THIN**: n = {report.n_class_faces}, under "
            f"{THIN_CLASS_N}, so its p05 and p95 are interpolated past the "
            f"extreme face rather than witnessed by one.  Read it as the "
            f"class's spread, never as a bound.")
        lines.append("")
    lines.append("`class-explained` = below the population's p05 and inside "
                 "its class's — a house choice, not a defect.  `below-both` "
                 "is the finding: a letter neither the population nor the "
                 "house it claims would own.")
    lines.append("")
    lines.append("| glyph | class faces | soft IoU vs class map | inside class "
                 "envelope | missed class consensus | class band (p05–p95) | "
                 "reading |")
    lines.append("|---|---|---|---|---|---|---|")
    for name in sorted(rows):
        row = rows[name]
        band = row.get("band")
        lines.append(
            f"| {name} | {row['n_faces']} | {row['soft_iou']} | "
            f"{float(row['inside_envelope']):.1%} | "
            f"{float(row['missed_consensus']):.1%} | "
            + (f"{band[0]}–{band[1]} | " if band else "— | ")
            + f"{row.get('verdict', '—')} |")
    lines.append("")
    return lines


def markdown(report: EnvelopeReport) -> str:
    """The envelope report as a human-readable markdown page."""
    lines: list[str] = []
    lines.append(f"# Tier 2 — ink envelope — {report.genome} / "
                 f"{report.renderer}")
    lines.append("")
    lines.append(f"Population: {report.n_faces} wide faces "
                 f"(`refdata/wide/`, provenance in `MANIFEST.md`). "
                 f"x-height {report.x_height_px:g} px; envelope at "
                 f"{report.envelope_fraction:.0%} of faces, high consensus at "
                 f"{report.consensus_fraction:.0%}.")
    lines.append("")
    lines.append("This is **this pair's** score, not the engine's "
                 "(EVALUATION-POPULATION §2.4).")
    lines.append("")
    if not report.glyphs:
        for note in report.notes:
            lines.append(f"- {note}")
        lines.append("")
        return "\n".join(lines)

    banded = any("in_band" in row for row in report.glyphs.values())
    header = ("| glyph | faces | soft IoU vs map | inside envelope | "
              "missed consensus |")
    rule = "|---|---|---|---|---|"
    if banded:
        header += " population band (p05–p95) | in band |"
        rule += "---|---|"
    lines.append("## Per glyph")
    lines.append("")
    if banded:
        lines.append(
            "The band is the population's own leave-one-out disagreement "
            "(EVALUATION-POPULATION §2.3), so it is a **two-sided** "
            "description and only one side is a defect: below p05 is a letter "
            "the population would not own, while above p95 is a letter that "
            "agrees with the population's *mean* better than its own members "
            "do — which is what a face drawn at the centre of the space is "
            "supposed to do, not a fault.")
        lines.append("")
    lines.append(header)
    lines.append(rule)
    for name in sorted(report.glyphs):
        row = report.glyphs[name]
        line = (f"| {name} | {row['n_faces']} | {row['soft_iou']} | "
                f"{row['inside_envelope']:.1%} | "
                f"{row['missed_consensus']:.1%} |")
        if banded:
            band = row.get("band")
            line += (f" {band[0]}–{band[1]} |" if band else " — |")
            if not band:
                line += " — |"
            elif row["in_band"]:
                line += " yes |"
            elif float(row["soft_iou"]) > float(band[1]):
                line += " above |"      # not a defect; see the note above
            else:
                line += " **below** |"

        lines.append(line)
    lines.append("")

    lines.extend(_class_section(report))

    if report.summary:
        lines.append("## Summary")
        lines.append("")
        for key, value in report.summary.items():
            lines.append(f"- `{key}`: {value}")
        lines.append("")

    if any("fit" in row for row in report.glyphs.values()):
        lines.append("## Fit test (per-face, NOT a population score)")
        lines.append("")
        lines.append("Soft IoU against the face(s) this genome declares as its "
                     "target.  BOUNDARIES §2.6: a fit target for a genome "
                     "derived from it, never the engine's quality bar.")
        lines.append("")
        lines.append("| glyph | face | soft IoU |")
        lines.append("|---|---|---|")
        for name in sorted(report.glyphs):
            for label, value in sorted(report.glyphs[name].get("fit", {}).items()):
                lines.append(f"| {name} | {label} | {value} |")
        lines.append("")

    if report.notes:
        lines.append("## Notes")
        lines.append("")
        for note in report.notes:
            lines.append(f"- {note}")
        lines.append("")
    return "\n".join(lines)
