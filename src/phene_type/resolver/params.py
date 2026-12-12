"""The parameter environment: the base genome overlaid by the genome (§5).

``corpus/params.yaml`` is the closed set of ``$role.param`` NAMES and
``genomes/base.yaml`` states a value for each of them; a house genome supplies
a sparse overlay on top.  A genome naming a parameter the registry does not
define is an error, which is the whole point of having a registry (decision 5).

The two jobs are kept apart: the registry states NAMES, the base genome states
VALUES.  A value is a number about how a letter should sit inside a freedom,
which BOUNDARIES §1 calls style and puts in the genomes, so the registry holds
no defaults of its own.

The environment is a plain nested mapping ``role -> param -> value`` with
values either ``float`` or ``str`` (enum-valued params only).  Iteration order
is sorted everywhere so downstream serialization is byte-stable.
"""

from __future__ import annotations

from typing import Mapping

from phene_type.model.description import Genome, ParamRegistry
from phene_type.model.errors import ResolveError
from phene_type.model.resolved import ParamValue
from phene_type.model.weight import WeightLaw
from phene_type.resolver import bridge

__all__ = ["build_environment", "role_style", "terminal_role_overlays",
           "weight_law"]

#: The role whose block ``terminal_roles:`` overlays.  Named once, here, so
#: the registry stays the closed set and nothing restates its parameters.
_TERMINAL_ROLE = "terminal"

#: Which role entries a segment of a given role is styled by (ARCHITECTURE
#: §7.2).  The aliases are deliberate co-variation: loop and tail follow the
#: bowl, the ear follows the crossbar, and a shoulder carries both its own
#: arch parameters and the bowl curvature its ``arc`` form uses.
#:
#: ``tittle`` carries ``dot`` as well as ``bowl``: the ``dot`` entry is the dot
#: DEVICE's own registry block (its ``shape``), and every mark whose dot is a
#: ``tittle``-role edge -- the period's point, the comma's head, i's and j's
#: tittle -- reads it.  Feature-keyed, never letter-keyed: nothing here names a
#: glyph, and a glyph that draws no dot reads nothing.
_STYLE_SOURCES: Mapping[str, tuple[str, ...]] = {
    "arm": (), "bowl": ("bowl",), "crossbar": ("crossbar",), "ear": ("crossbar",),
    "leg": (), "link": ("link",), "loop": ("bowl",),
    "shoulder": ("shoulder", "bowl"), "spine": ("spine",), "spur": (),
    "stem": (), "tail": ("bowl",), "tittle": ("bowl", "dot"),
}


def build_environment(registry: ParamRegistry, genome: Genome,
                      base: Mapping[str, Mapping[str, ParamValue]] | None = None
                      ) -> dict[str, dict[str, ParamValue]]:
    """Base genome ⊕ ``genome.roles``; unknown names are errors.

    The floor is ``genomes/base.yaml``, and there is no fallback behind it:
    a registry parameter the base genome does not state has no value, so this
    raises rather than resolving one out of thin air.
    """
    from phene_type.schema.loader import base_params      # local: import cycle

    floor = base_params() if base is None else base
    environment: dict[str, dict[str, ParamValue]] = {
        role: dict(entries) for role, entries in sorted(floor.items())
        if role in registry.params
    }
    missing = sorted(f"{role}.{param}"
                     for role, entries in registry.params.items()
                     for param in entries
                     if param not in environment.get(role, {}))
    if missing:
        raise ResolveError(
            f"the registry declares {missing} and the base genome states no "
            f"value for them; the registry has no default, so a "
            f"parameter with no base value cannot resolve (genomes/base.yaml)")
    for role in sorted(genome.roles):
        for param in sorted(genome.roles[role]):
            if not registry.has(role, param):
                raise ResolveError(
                    f"genome {genome.name!r} sets unknown parameter "
                    f"${role}.{param}; the registry defines "
                    f"{sorted(registry.params.get(role, {}))} for role {role!r}")
            environment[role][param] = genome.roles[role][param]
    return environment


def terminal_role_overlays(registry: ParamRegistry, genome: Genome
                           ) -> dict[str, dict[str, ParamValue]]:
    """``genome.terminal_roles`` checked against the registry, ``{}`` if none.

    The genome loader has already closed the KEY set (the 13 anatomy roles);
    this closes the VALUE set the same way :func:`build_environment` closes
    ``roles:`` -- against ``corpus/params.yaml``'s own ``terminal`` entries,
    so a typo is a hard error and the registry is still the only place the
    parameter names live.
    """
    return _checked_overlay(registry, genome, "terminal_roles",
                            genome.terminal_roles)


def cap_terminal_role_overlays(registry: ParamRegistry, genome: Genome
                               ) -> dict[str, dict[str, ParamValue]]:
    """``genome.cap_terminal_roles`` checked the same way, ``{}`` if none:
    the per-stroke-role overlay a CAP-frame glyph takes on top of
    :func:`terminal_role_overlays`."""
    return _checked_overlay(registry, genome, "cap_terminal_roles",
                            genome.cap_terminal_roles)


def _checked_overlay(registry: ParamRegistry, genome: Genome, block: str,
                     overlay) -> dict[str, dict[str, ParamValue]]:
    out: dict[str, dict[str, ParamValue]] = {}
    for role in sorted(overlay):
        entries = overlay[role]
        out[role] = {}
        for param in sorted(entries):
            if not registry.has(_TERMINAL_ROLE, param):
                raise ResolveError(
                    f"genome {genome.name!r} sets unknown parameter "
                    f"${_TERMINAL_ROLE}.{param} under {block}.{role}; "
                    f"the registry defines "
                    f"{sorted(registry.params.get(_TERMINAL_ROLE, {}))} for "
                    f"role {_TERMINAL_ROLE!r}")
            out[role][param] = entries[param]
    return out


def role_style(role: str, environment: Mapping[str, Mapping[str, ParamValue]]
               ) -> dict[str, ParamValue]:
    """Resolved parameters relevant to one anatomy role, flattened."""
    style: dict[str, ParamValue] = {}
    for source in _STYLE_SOURCES.get(role, ()):
        for name in sorted(environment.get(source, {})):
            style[name] = environment[source][name]
    return dict(sorted(style.items()))


def weight_law(environment: Mapping[str, Mapping[str, ParamValue]],
               genome: Genome) -> WeightLaw:
    """The nominal weight law for this genome (ARCHITECTURE §7.1/§7.2)."""
    return WeightLaw(
        # Every presentation parameter the resolver
        # consumes crosses through the `nominal-ink` bridge accessor.
        stem=bridge.stem_weight(genome),
        contrast=bridge.contrast(genome),
        bowl_weight=bridge.bowl_weight(environment),
        crossbar_weight=bridge.crossbar_weight(environment),
        shoulder_taper=bridge.shoulder_taper(environment),
        shoulder_rise=bridge.shoulder_rise(environment),
        shoulder_fall=bridge.shoulder_fall(environment),
        dot_width=bridge.dot_width(environment),
        # The dot device's width is measured in LOWERCASE stems whatever
        # frame its host is drawn in, so the law
        # carries that stem separately from the one a cap-framed glyph swaps
        # in.  Both start equal here; only the cap frame separates them.
        dot_stem=bridge.stem_weight(genome),
        stress=bridge.stress(genome),
    )
