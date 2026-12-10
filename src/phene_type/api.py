"""The public Python API of PheneType — the whole supported surface.

Everything a third party is meant to use is importable from **this module**
and nowhere else::

    from phene_type import api

    corpus = api.load_corpus()                      # corpus + ledger
    genome = api.load_genome("neutral-grotesque")   # style
    result = api.build(corpus, genome, renderer="grotesque")
    api.save_font(result.font, "phene_type.otf")

Names *not* listed in :data:`__all__` are internal: they may move, change
shape or disappear in any release, including a patch release.  The stability
contract, and the list of workflows deliberately left internal, is
``docs/API.md``; the renderer-author's guide is ``docs/RENDERERS.md``.

The surface mirrors the five tiers of ``docs/BOUNDARIES.md`` — descriptions
and observations and style in, a font out, measurements about it on the side —
in five groups:

**Loading (descriptions, observations and style in)**
    :func:`load_corpus`, :func:`load_genome`, :func:`shipped_genomes`,
    :func:`preview_genomes`

**Checking**
    :func:`validate`, :func:`format_diagnostics`

**The pipeline (a font out)**
    :func:`resolve`, :func:`build`, :func:`save_font`, :func:`to_svg_path`

**Genomes (what the dials are, and turning them)**
    :func:`describe_genome`, :class:`Dial`, and
    :meth:`Genome.with_params <phene_type.model.description.Genome.with_params>`

**Renderers (pluggable)**
    :class:`Renderer`, :func:`register_renderer`, :data:`renderers`
    (call it for the registry; ``renderers.edge_profile``,
    ``renderers.PROFILE_ROWS`` and ``renderers.DEFAULT_BAND`` are the
    renderer author's three), :class:`RenderedGlyph`, :class:`EdgeProfile`,
    :class:`UnsupportedTerminal`, :class:`ContractError`, :class:`FrameError`

**Measuring (against the reference measurements, when they are present)**
    :func:`evaluate`, :func:`glyph_shape`, :func:`compare_glyphs`, and
    :class:`NotScoredError`, which :func:`evaluate` raises for a showcase
    build

Default-path resolution is the only implicit behaviour, and it is documented
per function: :func:`load_corpus` with no argument finds the shipped corpus
and the ledger beside it, :func:`load_genome` resolves a bare name against the
shipped genome directory, and :func:`evaluate` looks for reference fonts under
``refdata/`` and scores what it finds.  The renderer registry is the one
process-global; :func:`build` accepts a renderer *instance* so that nothing
forces you to touch it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Iterable, Sequence

from fontTools.ttLib import TTFont

from phene_type import __version__
from phene_type.build import driver as _driver
from phene_type.build import otf as _otf
from phene_type.build.driver import BuildResult
from phene_type.evaluate import gates as _gates
from phene_type.evaluate import shape as _shape
from phene_type.evaluate import skeleton_eval as _skeleton
from phene_type.evaluate.skeleton_eval import SkeletonReport
from phene_type.evaluate.gates import GateReport
from phene_type.evaluate.raster import GlyphShape
from phene_type.evaluate.shape import ShapeComparison
from phene_type.model.description import (AxisSetting, Corpus, Genome,
                                          TunableSetting)
from phene_type.model.errors import Diagnostic, PheneTypeError
from phene_type.model.errors import format_diagnostics as _format_diagnostics
from phene_type.model.resolved import ResolvedGlyph
from phene_type.render import base as _render_base
from phene_type.render import frame as _frame
from phene_type.render import noise as _noise
from phene_type.render import profiles as _profiles
from phene_type.render.deform import deform as _deform
from phene_type.render.base import (
    PROFILE_ROWS as _PROFILE_ROWS,
    Contour,
    ContractError,
    CubicSegment,
    EdgeProfile,
    FrameError,
    NotScoredError,
    Point,
    Relaxations as _Relaxations,
    RenderedGlyph,
    Renderer,
    UnsupportedTerminal,
)
from phene_type.render.profiles import DEFAULT_BAND as _DEFAULT_BAND
from phene_type.resolver.resolve import ResolveResult
from phene_type.resolver.resolve import resolve_with_diagnostics as _resolve
from phene_type.schema import envelopes as _envelopes
from phene_type.schema import loader as _loader
from phene_type.schema.validate import validate as _validate

if TYPE_CHECKING:                     # the return type of load_axes only
    from phene_type.schema.axes import AxisRegistry as _AxisRegistry

__all__ = [
    # --- loading: strata 1-3 in ---------------------------------------
    "load_corpus",
    "load_genome",
    "load_axes",
    "shipped_genomes",
    "preview_genomes",
    # --- checking -----------------------------------------------------
    "validate",
    "format_diagnostics",
    # --- the pipeline: a font out -------------------------------------
    "resolve",
    "build",
    "save_font",
    "to_svg_path",
    # --- genomes: what the dials are, and turning them -----------------
    "describe_genome",
    "Dial",
    # --- renderers: pluggable -----------------------------------------
    "Renderer",
    "register_renderer",
    "renderers",
    # --- measuring: against the reference measurements ----------------
    "evaluate",
    "evaluate_skeleton",
    "glyph_shape",
    "compare_glyphs",
    # --- types you need in order to write a signature -----------------
    "BuildResult",
    "Contour",
    "CubicSegment",
    "Corpus",
    "Diagnostic",
    "EdgeProfile",
    "GateReport",
    "Genome",
    "GlyphShape",
    "Point",
    "RenderedGlyph",
    "ResolveResult",
    "ResolvedGlyph",
    "ShapeComparison",
    "SkeletonReport",
    "PheneTypeError",
    "UnsupportedTerminal",
    "ContractError",
    "FrameError",
    "NotScoredError",
    "__version__",
]


# ---------------------------------------------------------------------------
# loading — descriptions, observations and style in
# ---------------------------------------------------------------------------

def load_corpus(root: str | Path | None = None, *,
                ledger: str | Path | None = None) -> Corpus:
    """Load a corpus: the descriptions joined to an observation ledger.

    ``root`` is a corpus directory; ``None`` (the default) means **the corpus
    that ships with this package** — 101 characters plus ``params.yaml``,
    ``identity.yaml`` and ``alternate-conflicts.yaml``.

    ``ledger`` names an observation ledger explicitly.  When it is ``None``
    the ledger is resolved in two steps, in this order: a ``observed.yaml``
    inside ``root`` wins (that is how a corpus *bundle* — someone else's
    descriptions with their own ledger — is handed over as one directory),
    otherwise the shipped ledger beside the package is used.  The shipped
    corpus carries no ledger of its own, so for the default call the second
    step is always the one that fires.

    Loading is **strict**: an unknown key, a duplicate key or a missing
    required field anywhere in the corpus raises
    :class:`~phene_type.model.errors.SchemaError`, a subclass of
    :class:`PheneTypeError`.  Strictness is not validation — run
    :func:`validate` for the rule set.

    >>> corpus = load_corpus()
    >>> len(corpus.characters)
    101
    """
    return _loader.load_corpus(None if root is None else Path(root),
                               ledger=None if ledger is None else Path(ledger))


def load_genome(genome: str | Path, *, preview: bool = False) -> Genome:
    """Load a style genome by shipped name **or** by path.

    A bare name — ``"humanist"`` — resolves against the genome directory that
    ships with the package; see :func:`shipped_genomes` for what is there.  A
    path to a ``.yaml``/``.yml`` file that exists is loaded as written, which
    is how you use a genome of your own.  Anything else is treated as a name,
    so a typo raises ``FileNotFoundError`` naming the shipped file it looked
    for, rather than a confusing "not a directory" from somewhere deeper.

    ``preview=True`` loads a **preview** genome by name instead — one of
    :func:`preview_genomes`, installed so it can be tried but not shipped.
    The keyword is the label: a preview is never reached by its bare name, so
    no caller gets one without asking for it.  There is none at present.

    A genome names the renderer it is drawn by; build it with that one
    (``renderer=genome.renderer``) unless you mean another.

    >>> load_genome("neutral-grotesque").name
    'neutral-grotesque'
    >>> load_genome("serif-slab").renderer
    'serif'
    """
    if preview:
        name = str(genome)
        if name not in preview_genomes():
            raise FileNotFoundError(
                f"no preview genome {name!r}; the previews are "
                f"{list(preview_genomes())}")
        return _loader.load_genome(_loader.preview_root() / f"{name}.yaml")
    candidate = Path(genome)
    if candidate.suffix in (".yaml", ".yml") and candidate.exists():
        return _loader.load_genome(candidate)
    shipped = _loader.genome_root() / f"{genome}.yaml"
    if not shipped.is_file() and str(genome) in preview_genomes():
        raise FileNotFoundError(
            f"{genome!r} is a preview, not a shipped genome: load it with "
            f"load_genome({str(genome)!r}, preview=True)")
    return _loader.load_genome(shipped)


def load_axes(root: str | Path | None = None) -> "_AxisRegistry":
    """The axis registry — the shared knobs, and what each one gears.

    ``corpus/axes.yaml``, parsed and checked: one
    :class:`~phene_type.schema.axes.Axis` per named knob, each holding the
    :class:`~phene_type.schema.axes.Drive` gearings it applies and the ones it
    records but refuses.  ``root`` is a corpus directory; ``None`` (the
    default) means the corpus that ships with this package.

    A genome turns one by stating ``axes: {contrast: 0.7}``, or by
    :meth:`Genome.with_params <phene_type.model.description.Genome.with_params>`
    with ``{"axes.contrast": 0.7}``; this is the call that says what that
    would move.

    >>> sorted(load_axes().names())
    ['contrast', 'spine-asymmetry', 'weight']
    >>> for carrier in sorted(load_axes()["contrast"].drives):
    ...     print(carrier)
    bowl.weight
    crossbar.height
    crossbar.weight
    junction.taper
    weights.contrast
    """
    from phene_type.schema import axes as _axes_module
    return _axes_module.load_axes(_axes_module.axes_path(
        None if root is None else Path(root)))


def shipped_genomes() -> tuple[str, ...]:
    """Names of the genomes that ship with this package, sorted.

    Each is accepted by :func:`load_genome`.  Two of the six
    (``test-double-storey``, ``test-single-storey``) exist to exercise the
    alternate machinery and are not design proposals; the four that are are
    the sans ``neutral-grotesque``, ``humanist`` and ``demo-contrast``, drawn
    by the ``grotesque`` renderer, and the slab serif ``serif-slab``, drawn by
    ``serif``.  Each names its renderer (``genome.renderer``).  The previews
    (:func:`preview_genomes`) are not among them.

    >>> len(shipped_genomes()), "serif-slab" in shipped_genomes()
    (6, True)
    """
    return tuple(sorted(path.stem
                        for path in _loader.genome_root().glob("*.yaml")))


def preview_genomes() -> tuple[str, ...]:
    """Names of the **preview** genomes: installed, loadable, not shipped.

    A preview is a draft offered so it can be tried, labelled as what it is.
    It has not met the bar its own round set, so it is outside
    :func:`shipped_genomes`, outside the owner's specimen sign-off and outside
    the tier gates' record; its outlines may change more than a shipped
    genome's.  Load one with ``load_genome(name, preview=True)`` and build it
    with the renderer it names (``genome.renderer``).

    There is none at present: ``serif-slab``, the one preview, met the
    project's serif bar (0.75 on the gated median soft IoU against its own
    style's references, ``docs/TEST-PLAN.md``) and shipped on 2026-12-07,
    and the other serif draft, ``serif-transitional``, is not offered.

    >>> preview_genomes()
    ()
    """
    root = _loader.preview_root()
    return tuple(sorted(name for name in _loader.PREVIEW_GENOMES
                        if (root / f"{name}.yaml").is_file()))


# ---------------------------------------------------------------------------
# checking
# ---------------------------------------------------------------------------

def validate(corpus: Corpus, genome: Genome | None = None
             ) -> tuple[Diagnostic, ...]:
    """Run every static rule over a corpus; return all findings.

    The result holds **both** errors and warnings, in file order; test
    ``d.severity == "error"`` to decide whether to proceed.  An empty result
    means the corpus passed everything.

    "Every static rule" is the whole gate set, not a subset: the
    DESCRIPTION-SPEC §10 placement, graph, counter and identity rules, the
    construct checks, the generic-name rule, the coarse-literal
    linter (V2 F4) and, for a corpus that carries an observation ledger, the
    F10 no-magnitudes gate and the F11 ledger-integrity check.  This is why
    the API exposes no separate ``lint`` or ``ledger`` entry point — asking
    the same question a second way is how two answers start to disagree.

    Passing ``genome`` additionally checks that genome's parameter names,
    alternate selections and alternate conflicts against the corpus's registry.
    """
    return _validate(corpus, genome)


def format_diagnostics(diagnostics: Sequence[Diagnostic]) -> str:
    """Render diagnostics as the block the ``phene-type`` command prints.

    One line per finding, ``severity code where: message``, grouped and in the
    order given.  Exported because :func:`validate`, :func:`resolve` and
    :attr:`BuildResult.diagnostics` all hand back structured findings and
    every consumer would otherwise write this function again — including the
    CLI, which is written against this API and prints exactly this.
    """
    return _format_diagnostics(tuple(diagnostics))


# ---------------------------------------------------------------------------
# genomes — what the dials are, and turning them
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Dial:
    """One settable value of a genome, with the population band around it.

    ``path`` is the dotted spelling :meth:`Genome.with_params` takes —
    ``"metrics.x_height"``, ``"roles.bowl.weight"``,
    ``"tunables.aperture_floor"``.  ``value`` is what the genome states there,
    verbatim, so a dial read out and written back is a round trip.  ``kind``
    is the block it came from (``"metrics"``, ``"roles"``, ``"tunables"``, …),
    ``"axis:<name>"`` for a dial a shared knob geared, and ``"stems"`` for a
    width the genome states as a multiple of the lowercase stem
    (``stems(<k>)``): its ``value`` is the em width that comes to, it moves
    when ``weights.stem`` does, ``widths.scale`` leaves it alone, and writing
    a value back to it makes it an ordinary width from then on.

    ``low`` and ``high`` are the observed population range for the dial, where
    the ledger binds one to it, and ``None`` where it does not — a dial with no
    band is a choice nobody has measured, which is worth seeing rather than
    hiding.  For a ``tunables`` dial the genome's ``value`` is a **delta** and
    the band is on ``neutral + value``; ``neutral`` is the corpus's own
    declared neutral for that feature.  Everywhere else ``neutral`` is
    ``None``.
    """

    path: str
    value: object
    kind: str
    low: float | None = None
    high: float | None = None
    neutral: float | None = None


def describe_genome(genome: Genome, *, corpus: Corpus | None = None
                    ) -> list[Dial]:
    """Every dial of a genome, its current value and its population band.

    This is the "what can I turn?" call.  It walks the genome's own blocks in
    reading order and returns one :class:`Dial` per settable value; pair it
    with :meth:`Genome.with_params` to turn one.

    ``corpus`` supplies the bands: a role parameter's comes from that style
    parameter's envelope declaration and a tunable's from the ledger row its
    declaration cites.  A parameter bound to a *proxy* row, or to one that
    needs a conversion to reach its units, reports no band: those numbers
    are indicative of the dial, not a range for it.  It defaults to the shipped corpus.  When the wide
    corpus's verdict artifacts are not installed, every band is ``None`` and
    the values are still reported.

    >>> dials = describe_genome(load_genome("neutral-grotesque"))
    >>> x = next(d for d in dials if d.path == "metrics.x_height")
    >>> x.kind, x.value
    ('metrics', 518.0)
    """
    if corpus is None:
        corpus = load_corpus()
    try:
        from phene_type.schema.evidence_check import load_wide
        wide = load_wide()
    except Exception:                                    # pragma: no cover
        wide = None
    bands: dict[str, tuple[float | None, float | None, float | None]] = {}
    if wide is not None:
        for carrier in _envelopes.registry_carriers(corpus):
            envelope = carrier.envelope
            if getattr(envelope, "proxy", False):
                # the row is a CORRELATE and not the quantity, so its numbers
                # are indicative of the dial and not a range for it.  A
                # binding with an `as:` is the other case and is reported: the
                # row IS the quantity, in other terms, and `carrier_ranges`
                # states it in the dial's own units.
                continue
            observed, _classes = _envelopes.carrier_ranges(carrier, wide)
            if observed is None:
                continue
            for block in ("roles", "cap_roles", "terminal_roles"):
                bands[f"{block}.{carrier.name}"] = (observed[0], observed[1],
                                                    None)
        for feature, rows in _envelopes.landings(corpus, genome, wide).items():
            spans = [span for _d, _landed, span in rows if span is not None]
            if not spans:
                continue
            neutrals = {declaration.neutral for declaration, _l, _s in rows}
            bands[f"tunables.{feature}"] = (
                min(span[0] for span in spans),
                max(span[1] for span in spans),
                neutrals.pop() if len(neutrals) == 1 else None)
    out: list[Dial] = []
    for path in genome.paths():
        #: A dial an axis geared reports the AXIS as its kind, so that
        #: "what moved when I turned contrast?" is answerable from the
        #: description alone.  The value is the effective one either way:
        #: gearing happens at load, and a geared genome is an ordinary genome.
        kind = genome.axis_driven.get(path) or path.split(".", 1)[0]
        if path in genome.axis_driven:
            kind = f"axis:{kind}"
        #: A width stated in lowercase stems (``stems(<k>)``) reports the em
        #: value it comes to, and says it follows the stem.
        elif path.startswith("widths.") and \
                path.split(".", 1)[1] in genome.stem_widths:
            kind = "stems"
        value = _dial_value(genome, path)
        low, high, neutral = bands.get(path, (None, None, None))
        out.append(Dial(path=path, value=value, kind=kind, low=low, high=high,
                        neutral=neutral))
    return out


def _dial_value(genome: Genome, path: str) -> object:
    """The genome's own value at one dotted path, as the file states it."""
    if path == "widths.scale":
        return genome.width_scale
    block, _, rest = path.partition(".")
    cursor: object = getattr(genome, block)
    for key in rest.split("."):
        cursor = cursor[key]                             # type: ignore[index]
    if isinstance(cursor, TunableSetting):
        return cursor.delta
    if isinstance(cursor, AxisSetting):
        return cursor.t
    return cursor


# ---------------------------------------------------------------------------
# the pipeline — a font out
# ---------------------------------------------------------------------------

def resolve(corpus: Corpus, genome: Genome, *, seed: int | None = None,
            validate: str = "full",
            glyphs: Iterable[str] | None = None) -> ResolveResult:
    """Apply a genome to a corpus: descriptions in, concrete skeletons out.

    This is the stage a renderer consumes.  Every number in a
    :class:`ResolvedGlyph` is concrete font units — the genome has been
    applied, the placements solved, the junctions and terminals assembled —
    and nothing in it knows which renderer will draw it.

    ``seed`` defaults to the genome's own ``seed``; pass one to reproduce a
    specific run.

    ``validate`` chooses the static rule set run first — ``"full"`` (the
    default, every rule including this project's authorship discipline),
    ``"structural"`` (well-formedness only) or ``"none"``.  See "Building from
    your own descriptions" in ``docs/API.md``.

    ``glyphs`` restricts the run to the named characters, spelled as the
    corpus spells them — ``"a"``, ``"five"``, ``"question"``.  ``None`` (the
    default) resolves the lot.  Validation still runs over the whole corpus;
    an unknown name raises rather than resolving to nothing.

    >>> corpus, genome = load_corpus(), load_genome("neutral-grotesque")
    >>> sorted(resolve(corpus, genome, glyphs=["a", "question"]).glyphs)
    ['a', 'question']

    The return value carries the diagnostics as well as the glyphs, on
    purpose: a resolver warning that nobody looks at is a warning that does
    not exist.  Read ``result.glyphs`` for ``name -> ResolvedGlyph`` and
    ``result.diagnostics`` for what the run had to say about it.
    """
    return _resolve(corpus, genome, genome.seed if seed is None else seed,
                    validate=validate, glyphs=glyphs)


def build(corpus: Corpus, genome: Genome, *,
          renderer: str | Renderer = "monoline",
          seed: int | None = None,
          family: str | None = None,
          version: str = "0.1",
          epoch: int | None = None,
          validate: str = "full",
          glyphs: Iterable[str] | None = None) -> BuildResult:
    """Run the whole pipeline and return every stage's output.

    resolve → render → hygiene → space → kern → compile.  The result holds
    the compiled :class:`~fontTools.ttLib.TTFont` **and** every intermediate:
    ``.resolved`` (skeletons), ``.rendered`` (each renderer's raw contours and
    edge profiles), ``.outlines`` (the same contours unioned and cleaned),
    ``.compiled``, ``.spacing``, ``.kerning`` and ``.diagnostics`` (with
    ``.warnings`` for the warning half).  Nothing is thrown away, because the
    interesting questions are usually about a stage rather than the file.

    ``renderer`` is either a **registered name** (see :func:`renderers`) or a
    **renderer instance** you constructed yourself.  Passing an instance is
    how you try a renderer under development, and how you give one options —
    the registry can only construct with no arguments.  An instance is used
    exactly as a named renderer would be, including
    ``genome.renderer_params[renderer.name]``.

    ``validate`` chooses the static rule set run before the corpus is
    resolved: ``"full"`` (the default) runs every rule, including this
    project's authorship discipline — no authored magnitude, an evidence row
    behind every degree of freedom, ledger integrity, identity purity, the
    coarse-literal lint and the line budget.  ``"structural"`` runs only the
    rules that say a description is well formed, which is what an outside
    corpus of hand-written characters needs.  ``"none"`` skips the static pass;
    the resolver still raises on input it cannot resolve.  See "Building from
    your own descriptions" in ``docs/API.md``.

    ``glyphs`` restricts the build to the named characters, exactly as for
    :func:`resolve`, and every stage after the resolver follows: only those
    glyphs are rendered, cleaned, spaced and compiled, and kerning sees only
    the pairs among them — none at all for a single glyph.  A one-glyph build
    is a fraction of a second, which is what makes it useful while drawing.

    ``epoch`` overrides the ``head`` table's timestamps (``SOURCE_DATE_EPOCH``
    is read when it is ``None``), which is what makes two builds of the same
    inputs byte-identical.

    Raises :class:`PheneTypeError` when the genome's spacing is unsatisfiable,
    and ``KeyError`` naming what *is* available when ``renderer`` is a name
    nobody registered.

    100 characters are drawn and ``space`` is metrics-only, so a build carries 101
    compiled entries; the font itself has 102 glyphs, because the compiler adds
    ``.notdef``.

    >>> result = build(load_corpus(), load_genome("neutral-grotesque"))
    >>> len(result.compiled), len(result.font.getGlyphOrder())
    (101, 102)
    """
    return _driver.build(corpus, genome, renderer=renderer, seed=seed,
                         family=family, version=version, epoch=epoch,
                         validate=validate, glyphs=glyphs)


def to_svg_path(contours: Sequence[Contour], *, precision: int = 2) -> str:
    """Serialise built contours as one SVG path ``d`` string.

    ``contours`` is what a build hands back at ``result.outlines[name]`` — a
    sequence of closed cubic contours (:data:`Contour`).  Each becomes ``M`` at its
    start point, one ``C`` per cubic segment, and a closing ``Z``; the
    subpaths are concatenated, so the ``d`` string carries the whole glyph and
    its counters, and the even-odd/non-zero question is the renderer's as
    usual.

    **Coordinates are font units, y up**, exactly as everywhere else in this
    system.  SVG's y axis points *down*, so the caller flips: the usual
    wrapper is ``<g transform="translate(0, {ascender}) scale(1, -1)">``, or a
    viewBox with a negative height.  Nothing is flipped here, because a
    function that silently changed the coordinate system would make the one
    number you wanted to check disagree with the build.

    ``precision`` is decimal places; trailing zeros are trimmed, so integer
    coordinates come out as integers.

    >>> square = (((0, 0), (0, 0), (10, 0), (10, 0)),
    ...           ((10, 0), (10, 0), (10, 10), (10, 10)),
    ...           ((10, 10), (10, 10), (0, 10), (0, 10)),
    ...           ((0, 10), (0, 10), (0, 0), (0, 0)))
    >>> to_svg_path([square])
    'M 0 0 C 0 0 10 0 10 0 C 10 0 10 10 10 10 C 10 10 0 10 0 10 C 0 10 0 0 0 0 Z'
    """
    def number(value: float) -> str:
        text = f"{round(float(value), precision):.{max(precision, 0)}f}"
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text or "0"

    parts: list[str] = []
    for contour in contours:
        if not contour:
            continue
        start = contour[0][0]
        parts.append(f"M {number(start[0])} {number(start[1])}")
        for _p0, c1, c2, p3 in contour:
            parts.append(f"C {number(c1[0])} {number(c1[1])} "
                         f"{number(c2[0])} {number(c2[1])} "
                         f"{number(p3[0])} {number(p3[1])}")
        parts.append("Z")
    return " ".join(parts)


def save_font(font: TTFont, path: str | Path) -> Path:
    """Write a compiled font to ``path``, creating parent directories.

    Returns the path written.  The file is an OTF (CFF outlines); the
    extension is yours to choose and is not inspected.
    """
    return _otf.save(font, path)


# ---------------------------------------------------------------------------
# renderers — pluggable
# ---------------------------------------------------------------------------

def _edge_profile(contours: Sequence[Contour], glyph: ResolvedGlyph, *,
                  band: Sequence[float] = _DEFAULT_BAND,
                  rows: int = _PROFILE_ROWS) -> EdgeProfile:
    """The exact edge profile of a set of contours (ARCHITECTURE §10).

    Every renderer must return one on its :class:`RenderedGlyph`, because it
    is what the spacing engine spaces from, and ARCHITECTURE §10 fixes how it
    is sampled down to the row centres and the ``±inf`` an empty row carries.
    This is the same helper every shipped renderer calls, exported so that a
    third-party renderer never has to re-derive the sampling and get it
    subtly wrong::

        from phene_type import api

        return api.RenderedGlyph(
            name=glyph.name, contours=contours,
            advance=glyph.frame.body_right - glyph.frame.body_left,
            profiles=api.renderers.edge_profile(contours, glyph))

    ``band`` is in x-heights and defaults to the shipped neutral genome's
    spacing band; ``rows`` defaults to the fixed ``PROFILE_ROWS``.  The
    computation is exact — cubic roots, not sampling — so it costs nothing in
    accuracy to call it on the final contours.
    """
    return _profiles.from_contours(contours, glyph.frame, band=band, rows=rows)


def _register_renderer(cls: type[Renderer]) -> type[Renderer]:
    """Register a renderer class under its ``name``; usable as a decorator.

    Subclassing :class:`Renderer` with a non-empty ``name`` already registers
    the class, so this is for making the registration visible at the
    definition site, or for re-registering after a registry has been cleared.
    Registering a second class under a name already taken raises
    ``ValueError`` rather than silently replacing it — see
    ``docs/RENDERERS.md`` for the three ways to make a renderer reachable and
    when each is right.
    """
    return _render_base.register(cls)


class _Renderers:
    """``api.renderers`` — the registry, plus what a renderer *author* needs.

    Call it for the registered names (``api.renderers()``); read its
    attributes for what only somebody writing a renderer uses:

    ``edge_profile(contours, glyph, *, band=…, rows=…)``
        the exact ARCHITECTURE §10 profile a ``RenderedGlyph`` must carry.
    ``PROFILE_ROWS``
        the fixed number of sample rows in one.
    ``DEFAULT_BAND``
        the shipped neutral genome's spacing band, in x-heights.
    ``Relaxations``
        what a renderer declares it does differently from the default
        contract, set on the class as ``relaxes`` (``docs/RENDERERS.md`` §8).
    ``describe(renderer)``, ``showcase()``
        what a renderer declares (name, tier, relaxations), and which
        registered renderers are showcase renderers.
    ``RendererInfo``
        the frozen record ``describe`` returns.
    ``geometry_seed(glyph, salt=0)``, ``value_noise(seed, channel, t)``,
    ``value_noise_2d(seed, channel, x, y)``
        deterministic noise seeded from the glyph's own centrelines, for a
        renderer that wants irregularity without reading which character it
        is drawing (``docs/RENDERERS.md``, "Irregularity without identity").
    ``deform(glyph, field, *, subdivide=4)``
        ``glyph`` redrawn through one point mapping, its junctions, terminals
        and counter mouths moved with its centrelines (ARCHITECTURE §7.3).
    ``ink_pieces(outline)``, ``stroke_components(glyph)``
        how many separate pieces of ink a cleaned outline draws, and how
        many connected strokes the skeleton has: a renderer that keeps the
        description's topology draws no more of the first than the second.
        A reading to run on your own glyphs; the build does not check it
        (``docs/RENDERERS.md`` §6).

    They live here rather than at the top level because the top level is what
    a *designer* reads, and three names nobody who is only building a font
    will ever call made that list longer without making it more useful.
    """

    #: Sample rows in an edge profile, fixed by ARCHITECTURE §10.
    PROFILE_ROWS = _PROFILE_ROWS
    #: The shipped neutral genome's spacing band, in x-heights.
    DEFAULT_BAND = _DEFAULT_BAND
    edge_profile = staticmethod(_edge_profile)
    deform = staticmethod(_deform)
    ink_pieces = staticmethod(_frame.ink_pieces)
    stroke_components = staticmethod(_frame.stroke_components)
    register = staticmethod(_register_renderer)
    Relaxations = _Relaxations
    RendererInfo = _render_base.RendererInfo

    @staticmethod
    def describe(renderer: str | Renderer | type[Renderer]
                 ) -> _render_base.RendererInfo:
        """What a renderer declares: ``name``, ``tier`` and ``relaxes``.

        ``renderer`` is a registered name, a class or an instance.  Raises
        ``KeyError`` for an unknown name, as :func:`build` does.
        """
        return _render_base.describe(renderer)

    @staticmethod
    def showcase() -> tuple[str, ...]:
        """The registered renderers whose tier is ``"showcase"``, sorted.

        A showcase renderer looks unlike the reference population on purpose:
        it is held to every build-time check and :func:`evaluate` refuses to
        score it (``docs/RENDERERS.md`` §8).
        """
        return tuple(name for name in _render_base.available()
                     if _render_base.tier_of(_render_base.get(name))
                     == "showcase")

    #: Deterministic noise from a glyph's own geometry (``render.noise``).
    geometry_seed = staticmethod(_noise.geometry_seed)
    value_noise = staticmethod(_noise.value_noise)
    value_noise_2d = staticmethod(_noise.value_noise_2d)

    def __call__(self) -> tuple[str, ...]:
        """Every registered renderer name, sorted.

        Includes the renderers that ship (the standard ``grotesque``,
        ``monoline`` and ``serif``, and the showcase renderers), any
        class you have defined with a ``name`` (a :class:`Renderer` subclass
        registers itself), and any third-party renderer installed under the
        ``phene_type.renderers`` entry-point group.
        """
        return _render_base.available()

    def __repr__(self) -> str:                           # pragma: no cover
        return f"<phene_type.api.renderers {list(self())}>"


#: The renderer namespace: call it for the names, read it for the author's
#: constants.  See :class:`_Renderers`.
renderers = _Renderers()

register_renderer = _register_renderer


#: The names moved under :data:`renderers` in this release, kept importable
#: from the top level for one more.
_MOVED = {
    "PROFILE_ROWS": "renderers.PROFILE_ROWS",
    "DEFAULT_BAND": "renderers.DEFAULT_BAND",
    "edge_profile": "renderers.edge_profile",
}


def __getattr__(name: str) -> object:
    """Serve the three renderer-author names that moved, with a warning."""
    if name in _MOVED:
        import warnings
        warnings.warn(
            f"phene_type.api.{name} moved to phene_type.api.{_MOVED[name]} "
            f"and will be removed in the next minor release",
            DeprecationWarning, stacklevel=2)
        return getattr(renderers, name.removeprefix("renderers."))
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# ---------------------------------------------------------------------------
# measuring — against the reference measurements, when they are present
# ---------------------------------------------------------------------------

def _showcase_refusal(name: str) -> NotScoredError:
    """The error :func:`evaluate` and ``phene-type eval`` raise for a showcase."""
    return NotScoredError(_render_base.showcase_exemption(name))


def evaluate(result: BuildResult, *,
             refdata: str | Path = "refdata",
             references: Sequence[tuple[str, object]] | None = None
             ) -> GateReport:
    """Score a build against TEST-PLAN §a (shape) and §b (junction density).

    §a compares every glyph to the best-matching reference face at matched
    x-height; §b measures junction ink density; the structural checks run
    regardless.  Read ``report.shape`` (median/min soft IoU, max HD95),
    ``report.junctions``, ``report.failures`` and ``report.passed``, or
    ``report.to_json()``.

    **§a needs reference fonts, and they are not distributed.**
    ``docs/BOUNDARIES.md`` §3 keeps the reference measurements unpublished,
    so an installed
    copy of PheneType has no ``refdata/`` at all.  When no reference face is
    found the report is honest about it: ``report.references`` is empty and
    ``report.shape`` is ``{}``, while §b and the structural checks still run.
    To measure shape without reference faces, use :func:`glyph_shape` and
    :func:`compare_glyphs` on two builds of your own.

    ``refdata`` is where the reference data is looked for (default
    ``refdata/``, relative to the working directory): both the reference faces
    and the counter-area means under ``<refdata>/metrics/``.  It steers
    *both*, because an argument that redirected only half of the lookup would
    be a half-truth.  ``references`` overrides the face search with
    ``(label, font)`` pairs you opened yourself, and leaves the counter means
    where ``refdata`` says.

    A build drawn by a **showcase** renderer is not scored: it raises
    :class:`NotScoredError` (a :class:`PheneTypeError`) saying so, because a showcase renderer's purpose
    is to look unlike the reference population (``docs/RENDERERS.md`` §8).
    Every build-time contract check has already run on it.
    """
    if result.renderer_tier == "showcase":
        raise _showcase_refusal(result.renderer_name)
    if references is None:
        # Deferred: `specimen` needs Pillow, which is in the `eval` extra and
        # NOT in a core install (pyproject `[project.optional-dependencies]`).
        try:
            from phene_type.evaluate import specimen as _specimen
        except ImportError as exc:                       # pragma: no cover
            raise ImportError(
                "evaluate() needs the reference-face loader, which needs "
                "Pillow: install the evaluation extra with "
                "`pip install phene-type[eval]`, or pass `references=`."
            ) from exc
        references = _specimen.load_references(refdata)
    counters = _gates.reference_counter_areas(
        Path(refdata) / "metrics" / "counter-areas.json")
    return _gates.evaluate(result.resolved, result.outlines, references,
                           genome=result.genome_name,
                           renderer=result.renderer_name,
                           counter_reference=counters,
                           style_class=getattr(result, "style_class", ""))


def evaluate_skeleton(resolved: ResolveResult, *,
                      genome: Genome | None = None) -> SkeletonReport:
    """Score the resolved SKELETON against the wide corpus -- tier 1.

    ``docs/research/EVALUATION-POPULATION.md`` §2.2.  Where :func:`evaluate`
    rasterises a finished font and folds corpus, genome, resolver, renderer
    and spacing into one number, this reads the :class:`ResolvedGlyph` set
    *before any renderer touches it* and asks whether the resolver placed
    structural points where a population of real faces places them: a
    z-score and band membership per adapted population measure, and as the
    headline the share of INVARIANT and BANDED measures the skeleton lands
    inside (``report.headline``), with ``report.outliers`` named.  It is the
    resolver's score over this corpus and genome -- never "the engine's",
    and never a renderer's.

    ``genome`` supplies the style class a BANDED row is judged against
    (derived from its two axes); without it the report says so in its notes and BANDED rows
    are judged against the whole population.  Needs only the installed
    verdict artifacts, so unlike §a it runs on a clean install.

    ``genome`` also names the renderer that draws it (``genome.renderer``).
    A population row measures ink, so where that renderer draws ink past the
    body -- the ``serif`` renderer's slabs -- each glyph's ink box is read as
    the body widened by that reach (:func:`phene_type.build.reach.reach_sides`,
    the reading by which a genome's widths were narrowed to the body).  The
    body renderer draws none, and nothing is drawn for a genome it draws.

    >>> corpus, genome = load_corpus(), load_genome("neutral-grotesque")
    >>> report = evaluate_skeleton(resolve(corpus, genome), genome=genome)
    >>> report.headline is None or 0.0 <= report.headline <= 1.0
    True
    """
    from phene_type.build import reach as _reach
    from phene_type.schema.evidence_check import load_wide
    sides = (_reach.reach_sides(resolved.glyphs, genome)
             if genome is not None else {})
    return _skeleton.evaluate(
        resolved, load_wide(),
        style_class=genome.style_class if genome is not None else "",
        genome=genome.name if genome is not None else "",
        reach=sides, renderer=genome.renderer if genome is not None else "")


def glyph_shape(result: BuildResult, name: str) -> GlyphShape:
    """One built glyph as a comparable shape: contours plus the font's x-height.

    The x-height is the *font's*, never the glyph's own ink height — every
    scale in the measurement harness is matched on it (TEST-PLAN §0), which
    is what makes two faces comparable at all.
    :meth:`~phene_type.evaluate.raster.ReferenceFont.shape` returns the same
    type for a reference face, so comparing against one is a change of
    argument rather than of code.

    Raises ``KeyError`` when ``name`` is not a glyph of this build.
    """
    glyph = result.resolved[name]
    return GlyphShape(name=name, contours=tuple(result.outlines[name]),
                      x_height=glyph.frame.x_height, upem=glyph.frame.upm,
                      source="phene-type")


def compare_glyphs(a: GlyphShape, b: GlyphShape) -> ShapeComparison:
    """Compare two glyph shapes at matched x-height (TEST-PLAN §a).

    Returns soft intersection-over-union (``iou``, and ``iou_width_normalized``
    with ``b``'s ink width scaled onto ``a``'s), the 95th-percentile and
    maximum Hausdorff distances in units of x-height (``hd95``, ``hd_max``),
    and ``ink_width_ratio``.  Soft IoU is ``Σ min / Σ max`` over antialiased
    coverage, so it is the ordinary Jaccard index on binary input and
    degrades gracefully on thin strokes.

    Both arguments may come from anywhere: two of your own genomes, two
    renderers' output for the same letter, or a build against a reference
    face.  Identical shapes score ``iou == 1.0`` and ``hd95 == 0.0``.
    """
    return _shape.compare_glyphs(a, b)
