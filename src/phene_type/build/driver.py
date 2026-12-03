"""The pipeline driver: resolve -> render -> hygiene -> space -> kern -> compile.

This is the one place that knows a renderer's *name*, and therefore the one
place that may inject ``StyleSlice.renderer_params`` (ARCHITECTURE decision 14
— the resolver emits it empty and stays renderer-blind).  Everything else here
is plumbing: it runs the stages of ARCHITECTURE §2 in order and hands back
every intermediate, because the evaluation harness and the tests need the
resolved skeletons and the rendered contours as much as they need the font.

Glyph build **order** is an input (``order=``) so TEST-PLAN §e.4 can shuffle it
and prove the compiled OTF does not depend on it; the compiler itself always
sorts, so the shuffle only exercises the driver.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable, Mapping, Sequence

from fontTools.ttLib import TTFont

from phene_type.build.otf import (
    CompiledGlyph,
    build_font,
    provisional_sidebearing,
    spaced_glyph,
    word_space_advance,
)
from phene_type.model.description import Corpus, Genome
from phene_type.model.errors import Diagnostic, PheneTypeError
from phene_type.model.resolved import ResolvedGlyph
from phene_type.render import base as render_base
from phene_type.render.base import Contour, RenderedGlyph
from phene_type.render.frame import check_frame
from phene_type.resolver.resolve import drawn_genome, resolve_with_diagnostics
from phene_type.spacing.kerning import (
    KerningPlan,
    KerningPolicy,
    plan as plan_kerning,
)
from phene_type.spacing.sidebearings import (
    GlyphSpacing,
    SpacingPolicy,
    check_solvable,
)
from phene_type import hygiene

__all__ = ["BuildResult", "build", "inject_renderer_params", "render_glyphs",
           "renderer_engine", "renderer_name"]


@dataclass(frozen=True)
class BuildResult:
    """Everything one build produced, from skeletons to the compiled font."""

    font: TTFont
    resolved: Mapping[str, ResolvedGlyph]
    rendered: Mapping[str, RenderedGlyph]
    outlines: Mapping[str, tuple[Contour, ...]]
    compiled: tuple[CompiledGlyph, ...]
    spacing: Mapping[str, GlyphSpacing]
    diagnostics: tuple[Diagnostic, ...]
    kerning: KerningPlan | None = None
    #: The genome's name and the renderer's registry name, carried so that a
    #: result can be scored without the caller repeating what it just built
    #: (``phene_type.api.evaluate``).  Both default to ``""`` for a result
    #: assembled by hand.
    genome_name: str = ""
    renderer_name: str = ""
    #: The genome's declared style class (``sans/grotesque``, ``serif``, ...),
    #: whose bands section b holds the build's two-stroke junctions to.
    style_class: str = ""
    #: The renderer's tier (``"standard"`` or ``"showcase"``); a showcase
    #: build is not scored against the reference population.
    renderer_tier: str = "standard"

    @property
    def warnings(self) -> tuple[Diagnostic, ...]:
        return tuple(d for d in self.diagnostics if d.severity == "warning")


def inject_renderer_params(glyph: ResolvedGlyph, genome: Genome,
                           renderer: str) -> ResolvedGlyph:
    """Attach ``genome.renderer_params[renderer]`` to a resolved glyph."""
    params = dict(genome.renderer_params.get(renderer, {}))
    if not params and not glyph.style.renderer_params:
        return glyph
    return replace(glyph, style=replace(glyph.style, renderer_params=params))


def renderer_engine(renderer: "str | render_base.Renderer"
                    ) -> "render_base.Renderer":
    """A renderer instance from a registry name, or the instance given.

    Accepting an instance is what lets a renderer be *handed* to the pipeline
    rather than registered into a process-global first: it is the door a
    renderer under development, or one that needs constructor options, comes
    through (``docs/RENDERERS.md``).  A ``str`` behaves exactly as it always
    has — look the name up and construct with no arguments.
    """
    if isinstance(renderer, str):
        return render_base.get(renderer)()
    return renderer


def renderer_name(renderer: "str | render_base.Renderer") -> str:
    """The registry name of a renderer given by name or by instance."""
    return renderer if isinstance(renderer, str) else renderer.name


def render_glyphs(resolved: Mapping[str, ResolvedGlyph], genome: Genome, *,
                  renderer: "str | render_base.Renderer" = "monoline",
                  order: Sequence[str] | None = None,
                  ) -> tuple[dict[str, RenderedGlyph],
                             dict[str, tuple[Contour, ...]]]:
    """Render and clean every glyph; ``order`` only changes the visiting order.

    Every glyph's cleaned outline then passes the frame check
    (:func:`phene_type.render.frame.check_frame`) against what the renderer
    declares in ``relaxes``; it is on for every renderer, registered or
    handed over, and raises :class:`~phene_type.render.base.FrameError`.
    The declaration is read off the engine's class; an engine instance that
    sets its own ``relaxes`` or ``tier`` is a
    :class:`~phene_type.render.base.ContractError`.  So is a glyph with
    stroke segments whose cleaned outline is empty, which neither the
    counter check nor the frame check would otherwise catch.
    """
    engine = renderer_engine(renderer)
    relaxes = render_base.declarations(engine)
    render_base.tier_of(engine)
    renderer = renderer_name(renderer)
    names = list(order) if order is not None else sorted(resolved)
    if sorted(names) != sorted(resolved):
        raise ValueError("build order must list exactly the resolved glyphs")
    rendered: dict[str, RenderedGlyph] = {}
    outlines: dict[str, tuple[Contour, ...]] = {}
    for name in names:
        glyph = inject_renderer_params(resolved[name], genome, renderer)
        drawing = engine.render(glyph)
        rendered[name] = drawing
        outlines[name] = hygiene.clean(
            drawing.contours, glyph=glyph,
            closed_counters=_closed_counters(drawing, relaxes, name))
        if glyph.segments and not outlines[name]:
            # nothing to count and nothing to reach: both checks would pass
            # an empty outline, so it is refused here instead
            raise render_base.ContractError(
                f"{name}: the renderer drew no ink for a glyph with "
                f"{len(glyph.segments)} stroke segment(s); its cleaned "
                f"outline is empty")
        check_frame(outlines[name], glyph, relaxes)
    return rendered, outlines


def _closed_counters(drawing: RenderedGlyph,
                     relaxes: "render_base.Relaxations",
                     name: str) -> int | None:
    """The closed-counter count hygiene checks ``drawing`` against.

    ``None`` under ``topology: preserved`` (hygiene reads the description's
    count); the renderer's own number under ``declared``.  Either way the
    check runs: a renderer that states a number it did not declare it would,
    or declares it would and does not, has broken the contract.
    """
    stated = drawing.closed_counters
    if relaxes.topology == "preserved":
        if stated is not None:
            raise render_base.ContractError(
                f"{name}: the renderer sets RenderedGlyph.closed_counters "
                f"({stated!r}) but declares topology 'preserved', under which "
                f"the description's count is checked; declare "
                f"Relaxations(topology='declared') to state its own")
        return None
    if (stated is None or isinstance(stated, bool)
            or not isinstance(stated, int) or stated < 0):
        raise render_base.ContractError(
            f"{name}: the renderer declares topology 'declared' and so must "
            f"set RenderedGlyph.closed_counters to a whole number >= 0 on "
            f"every glyph, not {stated!r}")
    return stated


def _metrics_only(glyph: ResolvedGlyph) -> bool:
    """A glyph with no strokes at all — ``space`` and friends."""
    return not glyph.segments


def build(corpus: Corpus, genome: Genome, *,
          renderer: "str | render_base.Renderer" = "monoline",
          seed: int | None = None, order: Sequence[str] | None = None,
          family: str | None = None, version: str = "0.1",
          epoch: int | None = None,
          policy: SpacingPolicy | None = None,
          kerning: KerningPolicy | None = None,
          kern: bool | None = None,
          validate: str = "full",
          glyphs: Iterable[str] | None = None) -> BuildResult:
    """Run the whole pipeline and return every stage's output.

    ``renderer`` is a registry name or a renderer *instance*
    (:func:`renderer_engine`); either way the name that keys
    ``genome.renderer_params`` is the same, and both are recorded on the
    result as ``renderer_name``.

    ``policy`` overrides the genome's spacing block (the evaluation harness
    uses it to build the provisional control); ``None`` reads
    ``genome.spacing``, which is what every shipped build does.

    Kerning is driven by ``genome.kerning``: a genome that states a
    ``kerning`` block gets the class-residual plan of
    :mod:`phene_type.spacing.kerning` compiled into GPOS, one that does not gets
    no GPOS at all.  ``kerning=`` overrides the derived policy (the evaluation
    harness sweeps the dead zone with it) and ``kern=False`` forces the
    kern-off control build regardless of the genome.

    ``validate`` is the static rule set run before resolving; see
    :func:`phene_type.resolver.resolve.resolve_with_diagnostics`.

    ``glyphs`` restricts the build to the named characters; every stage after
    the resolver follows, so spacing measures only those glyphs and kerning
    sees only the pairs among them (for one glyph, none).

    ``widths.scale`` is folded into the width table first
    (:func:`~phene_type.resolver.resolve.drawn_genome`), so every stage --
    the frames, the spacing, the word space -- reads the widths drawn.
    """
    seed = genome.seed if seed is None else seed
    genome = drawn_genome(corpus, genome, seed)
    result = resolve_with_diagnostics(corpus, genome, seed,
                                      validate=validate, glyphs=glyphs)
    resolved = dict(result.glyphs)
    rendered, outlines = render_glyphs(resolved, genome, renderer=renderer,
                                       order=order)

    if policy is None:
        policy = SpacingPolicy.from_genome(genome)
    unsolvable = check_solvable(policy)
    if unsolvable:
        # Refuse to compile rather than emit silent nonsense
        raise PheneTypeError(
            f"genome {genome.name!r} spacing is unsatisfiable for side "
            f"class(es) {', '.join(unsolvable)}: area {policy.area} x "
            f"multiplier must stay below depth {policy.depth} x |band| "
            f"{policy.band_height:.4f}")

    # ARCHITECTURE §9: the spacing band follows the glyph's
    # own frame, so the driver — the one stage that can see the corpus — hands
    # each character's ``frame.vertical`` to the spacing engine.  The resolver
    # stays frame-blind and ``ResolvedGlyph`` gains nothing.
    verticals = {name: letter.vertical
                 for name, letter in corpus.characters.items()}

    compiled: list[CompiledGlyph] = []
    spacing: dict[str, GlyphSpacing] = {}
    diagnostics = list(result.diagnostics)
    # metrics-only characters (DESCRIPTION-SPEC `advance_only`: space) never reach
    # the renderer — the resolver reports them separately, with no geometry to
    # resolve — so the driver gives them their advance and nothing else
    for name, codepoint in sorted(getattr(result, "advance_only", {}).items()):
        compiled.append(CompiledGlyph(
            name=name, codepoint=codepoint, contours=(),
            advance=word_space_advance(genome), left_sidebearing=0))
    for name in sorted(resolved):
        glyph = resolved[name]
        if _metrics_only(glyph):
            compiled.append(CompiledGlyph(
                name=name, codepoint=glyph.codepoint, contours=(),
                advance=word_space_advance(genome), left_sidebearing=0))
            continue
        try:
            entry, measured = spaced_glyph(name, glyph.codepoint,
                                           outlines[name], glyph.frame, policy,
                                           verticals.get(name, "x"))
        except ValueError as error:
            # a glyph with no ink inside the spacing band has no profile to
            # space from; even sidebearings are the recorded fallback
            body = glyph.frame.body_right - glyph.frame.body_left
            sidebearing = provisional_sidebearing(body)
            diagnostics.append(Diagnostic(
                "warning", "spacing-fallback", name,
                f"{error}; falling back to provisional even sidebearings"))
            entry = CompiledGlyph(
                name=name, codepoint=glyph.codepoint, contours=outlines[name],
                advance=int(round(body)) + 2 * sidebearing,
                left_sidebearing=sidebearing)
        else:
            spacing[name] = measured
        compiled.append(entry)
    kerning_plan = None
    wanted = bool(genome.kerning) if kern is None else bool(kern)
    if wanted and spacing:
        if kerning is None:
            kerning = KerningPolicy.from_genome(genome)
        kerning_plan = plan_kerning(
            outlines, {name: resolved[name].frame for name in spacing},
            spacing, upm=int(genome.metrics["upm"]),
            x_height=float(genome.metrics["x_height"]),
            policy=kerning, spacing_policy=policy,
            verticals={name: verticals.get(name, "x") for name in spacing})
    font = build_font(tuple(compiled), genome=genome, family=family,
                      version=version, epoch=epoch, kerning=kerning_plan)
    return BuildResult(font=font, resolved=resolved, rendered=rendered,
                       outlines=outlines, compiled=tuple(compiled),
                       spacing=spacing, diagnostics=tuple(diagnostics),
                       kerning=kerning_plan, genome_name=genome.name,
                       style_class=genome.style_class or "",
                       renderer_name=renderer_name(renderer),
                       renderer_tier=render_base.tier_of(
                           render_base.get(renderer)
                           if isinstance(renderer, str) else renderer))
