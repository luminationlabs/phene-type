"""The renderer plugin API (ARCHITECTURE §7) and its data types.

A renderer is *features in, contours out*: it consumes a
:class:`~phene_type.model.resolved.ResolvedGlyph` — in which the genome has
already been applied, so every number is concrete — and returns a
:class:`RenderedGlyph`.  It may use any strategy (centerline expansion,
two-sided construction, ...); the contract constrains the output, not the
method.

Contract obligations restated here because they are easy to lose:

* renderers are **pure and deterministic** — no file access, no genome, no
  global state, no ``set`` iteration reaching an output;
* returned contours are **closed cubic contours** and may overlap freely
  (:mod:`phene_type.hygiene` unions them), and their direction is not yet
  required to mean anything;
* a renderer must not fail on any valid corpus character, and must never
  carry a per-character special case — a character that needs one is a
  description-language defect to be filed against ``docs/DESCRIPTION-SPEC.md``.

``RenderedGlyph.advance`` is the *provisional body advance*: the spacing
engine replaces it from the edge profiles, so a renderer states the body
width and nothing about sidebearings.

Coordinates are font units with y = 0 on the baseline and x = 0 at the left
body edge; angles are degrees CCW from +x, as everywhere else in the system.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar

from phene_type.model.errors import PheneTypeError
from phene_type.model.resolved import ResolvedGlyph

__all__ = [
    "Contour",
    "ContractError",
    "CubicSegment",
    "EdgeProfile",
    "FrameError",
    "NotScoredError",
    "PROFILE_ROWS",
    "Point",
    "Relaxations",
    "RenderedGlyph",
    "Renderer",
    "RendererInfo",
    "TIERS",
    "TOPOLOGIES",
    "UnsupportedTerminal",
    "available",
    "declarations",
    "describe",
    "showcase_exemption",
    "tier_of",
    "get",
    "make",
    "register",
    "registry",
]

Point = tuple[float, float]
#: One cubic Bézier: ``(p0, c1, c2, p3)`` — the same shape as
#: :data:`phene_type.model.resolved.Cubic` and
#: :data:`phene_type.evaluate.raster.CubicSegment`, so contours pass straight
#: into the rasterizer.
CubicSegment = tuple[Point, Point, Point, Point]
#: A **closed** contour: consecutive segments share endpoints and the last
#: segment's endpoint equals the first segment's start point.
Contour = tuple[CubicSegment, ...]

#: Sample rows in an :class:`EdgeProfile`, fixed by ARCHITECTURE §10.
PROFILE_ROWS = 64


class UnsupportedTerminal(PheneTypeError):
    """A renderer met a terminal style it does not implement.

    ARCHITECTURE §5.2 reserves ``ball``, ``teardrop``, ``serif`` and
    ``flared``: they parse and validate but v0 renderers raise this.
    """


class ContractError(PheneTypeError):
    """A renderer broke the renderer contract (``docs/RENDERERS.md`` §1).

    The base of every contract failure the build driver detects on a
    renderer's output, as distinct from a failure of the description or the
    genome.
    """


class FrameError(ContractError):
    """A glyph's ink reaches past its reach box (``docs/RENDERERS.md`` §8).

    Raised by the build driver's frame check, which runs on every renderer.
    The declared way to draw further is :attr:`Renderer.relaxes`
    (``Relaxations(ink_reach=…)``).
    """


class NotScoredError(PheneTypeError):
    """A build was handed to scoring that scoring refuses by design.

    Raised by ``api.evaluate`` and ``phene-type eval`` for a build drawn by a
    showcase renderer (``docs/RENDERERS.md`` §8), which is not scored against
    the reference population.  Nothing is wrong with the build: every
    build-time contract check has already passed on it, which is why this is
    not a :class:`ContractError`.
    """


#: The values :attr:`Renderer.tier` may take.
TIERS = ("standard", "showcase")

#: The values :attr:`Relaxations.topology` may take.
TOPOLOGIES = ("preserved", "declared")


@dataclass(frozen=True)
class Relaxations:
    """What a renderer declares it does differently from the default contract.

    Every check is on by default; a renderer that needs room states how much,
    on the class, as ``relaxes = Relaxations(...)``, and is then held to what
    it declared.  The default instance relaxes nothing.

    ``ink_reach`` is how far past the glyph's frame and centrelines the ink may
    reach, beyond the one stem width every renderer is allowed, as a fraction
    of the em (``docs/RENDERERS.md`` §8).

    ``topology`` says whose closed-counter count the build checks the drawn
    outline against: ``"preserved"`` (the default) checks it against the
    description's closed counters; ``"declared"`` against the number the
    renderer states on every :class:`RenderedGlyph` it returns
    (``closed_counters``).  The check itself is never off.
    """

    ink_reach: float = 0.0
    topology: str = "preserved"

    def __post_init__(self) -> None:
        reach = self.ink_reach
        if (isinstance(reach, bool) or not isinstance(reach, (int, float))
                or not math.isfinite(reach) or reach < 0):
            raise ValueError(
                f"Relaxations.ink_reach must be a finite number >= 0 (a "
                f"fraction of the em), not {reach!r}")
        if self.topology not in TOPOLOGIES:
            raise ValueError(
                f"Relaxations.topology must be one of "
                f"{', '.join(map(repr, TOPOLOGIES))}, not {self.topology!r}")


@dataclass(frozen=True)
class EdgeProfile:
    """Leftmost/rightmost ink per sample row (ARCHITECTURE §10).

    ``band`` is the font-unit y range sampled (``genome.spacing.band`` ×
    x-height); the profile has :data:`PROFILE_ROWS` rows sampled at row
    *centres*, so row ``i`` reports the ink extremes on the line
    ``band[0] + (i + 0.5) · (band[1] − band[0]) / rows``.  A row with no ink
    carries ``+inf`` on the left and ``-inf`` on the right, which is what makes
    the spacing integral's "rows with no ink contribute ``cap``" fall out
    without a special case.
    """

    rows: int
    band: tuple[float, float]
    left: tuple[float, ...]
    right: tuple[float, ...]

    def __post_init__(self) -> None:
        if self.rows <= 0:
            raise ValueError("an edge profile needs at least one row")
        if len(self.left) != self.rows or len(self.right) != self.rows:
            raise ValueError(
                f"edge profile declares {self.rows} rows but carries "
                f"{len(self.left)} left / {len(self.right)} right values")

    @property
    def row_height(self) -> float:
        """Font units between adjacent sample rows."""
        return (self.band[1] - self.band[0]) / self.rows

    def row_y(self, index: int) -> float:
        """Font-unit y of row ``index``'s sample line (its centre)."""
        return self.band[0] + (index + 0.5) * self.row_height

    def has_ink(self, index: int) -> bool:
        """Whether row ``index`` met any ink."""
        return self.right[index] >= self.left[index]


@dataclass(frozen=True)
class RenderedGlyph:
    """One glyph's finished contours, pre-hygiene (ARCHITECTURE §7).

    ``closed_counters`` is how many closed counters the drawing encloses, set
    by a renderer that declares ``Relaxations(topology="declared")`` and by no
    other (``docs/RENDERERS.md`` §8).
    """

    name: str
    contours: tuple[Contour, ...]
    advance: float
    profiles: EdgeProfile
    closed_counters: int | None = None


class Renderer(ABC):
    """Base class of every renderer; ``name`` is its registry key.

    ``relaxes`` is what the renderer declares it does differently from the
    default contract (:class:`Relaxations`); the default relaxes nothing.

    ``tier`` is ``"standard"`` or ``"showcase"``.  A showcase renderer's
    purpose is to look unlike the reference population: it is held to every
    build-time contract check and is not scored against that population
    (``docs/RENDERERS.md`` §8).
    """

    name: ClassVar[str] = ""
    relaxes: ClassVar[Relaxations] = Relaxations()
    tier: ClassVar[str] = "standard"

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        declarations(cls)
        tier_of(cls)
        if getattr(cls, "name", ""):
            register(cls)

    @abstractmethod
    def render(self, glyph: ResolvedGlyph) -> RenderedGlyph:
        """Turn one resolved glyph into contours.  Pure and deterministic."""


def _declaring_class(renderer: "Renderer | type[Renderer]",
                     attribute: str) -> "type[Renderer]":
    """The class whose declarations count for ``renderer``.

    A declaration lives on the class.  An instance that carries its own
    ``relaxes`` or ``tier`` would let one engine turn a check off, or be
    recorded in a tier its class does not claim, so it is refused rather than
    read or silently ignored.
    """
    if isinstance(renderer, type):
        return renderer
    if attribute in getattr(renderer, "__dict__", {}):
        raise ContractError(
            f"this {_label(renderer)} instance sets its own {attribute!r}; a "
            f"renderer's declarations are read off its class, so declare "
            f"{attribute} on the class (a subclass, if one engine needs "
            f"different room)")
    return type(renderer)


def declarations(renderer: "Renderer | type[Renderer]") -> Relaxations:
    """The validated :class:`Relaxations` a renderer's class declares.

    Given an instance, reads its class, and refuses an instance that sets a
    ``relaxes`` of its own with :class:`ContractError`.  Run when a class is
    defined, when it is registered, by :func:`describe` and by the build
    driver on the engine it is handed, so a declaration that is not a
    ``Relaxations`` is refused before anything is drawn, and a class
    attribute reassigned after registration is what the build and
    :func:`describe` both read.
    """
    cls = _declaring_class(renderer, "relaxes")
    relaxes = getattr(cls, "relaxes", Relaxations())
    if not isinstance(relaxes, Relaxations):
        raise TypeError(
            f"{_label(cls)}.relaxes must be a Relaxations, not "
            f"{type(relaxes).__name__}")
    # re-run the field checks: a frozen dataclass can still be forced
    Relaxations.__post_init__(relaxes)
    return relaxes


def tier_of(renderer: "Renderer | type[Renderer]") -> str:
    """The validated tier a renderer's class declares.

    Given an instance, reads its class, and refuses an instance that sets a
    ``tier`` of its own, as :func:`declarations` does.
    """
    cls = _declaring_class(renderer, "tier")
    tier = getattr(cls, "tier", "standard")
    if tier not in TIERS:
        raise ValueError(
            f"{_label(cls)}.tier must be one of "
            f"{', '.join(map(repr, TIERS))}, not {tier!r}")
    return tier


@dataclass(frozen=True)
class RendererInfo:
    """What a renderer declares about itself: its name, tier and relaxations."""

    name: str
    tier: str
    relaxes: Relaxations


def describe(renderer: "str | Renderer | type[Renderer]") -> RendererInfo:
    """The declarations of a renderer given by name, class or instance."""
    if isinstance(renderer, str):
        renderer = get(renderer)
    return RendererInfo(name=getattr(renderer, "name", ""),
                        tier=tier_of(renderer),
                        relaxes=declarations(renderer))


def showcase_exemption(name: str) -> str:
    """Why a showcase renderer's build is not scored, and what still holds."""
    return (
        f"renderer {name!r} is a showcase renderer: showcase renderers look "
        f"unlike the reference population on purpose, so they are exempt "
        f"from the population-similarity gates (TEST-PLAN §a-§d and the "
        f"population tiers) and a score against them would mean nothing. "
        f"Every build-time contract check still holds on every build: "
        f"determinism, hygiene, the closed-counter check against what the "
        f"renderer declares, and the frame check against the ink_reach it "
        f"declares. Build it with `phene-type build --renderer {name}`.")


def _label(renderer: "Renderer | type[Renderer]") -> str:
    cls = renderer if isinstance(renderer, type) else type(renderer)
    return cls.__qualname__


#: name -> renderer class (ARCHITECTURE §7).  Subclasses with a non-empty
#: ``name`` register themselves on definition.
registry: dict[str, type[Renderer]] = {}


def register(cls: type[Renderer]) -> type[Renderer]:
    """Add a renderer class to :data:`registry`; usable as a decorator."""
    name = getattr(cls, "name", "")
    if not name:
        raise ValueError(f"{cls.__name__} has no registry name")
    declarations(cls)
    tier_of(cls)
    existing = registry.get(name)
    if existing is not None and existing is not cls:
        raise ValueError(
            f"renderer name {name!r} is already registered to "
            f"{existing.__module__}.{existing.__qualname__}")
    registry[name] = cls
    return cls


def _load_entry_points() -> None:
    """Register third-party renderers from the ``phene_type.renderers`` group.

    A plugin that fails to import is skipped rather than allowed to break the
    shipped renderers; asking for its name then fails with the ordinary
    "unknown renderer" error, naming what *is* available.
    """
    from importlib.metadata import entry_points

    for entry in entry_points(group="phene_type.renderers"):
        if entry.name in registry:
            continue
        try:
            register(entry.load())
        except Exception:  # pragma: no cover - depends on installed plugins
            continue


def available() -> tuple[str, ...]:
    """Every registered renderer name, sorted."""
    _load_entry_points()
    return tuple(sorted(registry))


def get(name: str) -> type[Renderer]:
    """The renderer class registered under ``name``."""
    if name not in registry:
        _load_entry_points()
    try:
        return registry[name]
    except KeyError:
        raise KeyError(
            f"unknown renderer {name!r}; available: {', '.join(available())}"
        ) from None


def make(name: str, **options: object) -> Renderer:
    """Instantiate the renderer registered under ``name``."""
    return get(name)(**options)  # type: ignore[call-arg]
