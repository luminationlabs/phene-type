"""F12 -- stage isolation, in the §5.3 form.

Round one claimed presentation parameters "never influence the skeleton" and
named ``terminal.style`` as the byte-identity fixture; the review ran the
fixture and it FAILED on 50 of 64 glyphs.  §5.1 re-founds the claim on what
the code actually does:

    A stage tag names the parameter's PRIMARY LOCUS -- the stage whose output
    expresses its intent.  It is a classification, not an isolation
    guarantee.  The isolation guarantees are carried by an enumerated BRIDGE
    list: the declared crossings where the resolver legitimately reads
    presentation-tagged parameters.  Everything off the bridge list IS
    isolation-guaranteed, and F12 tests exactly that.

This module is the **grep half**, and it makes the audit mechanical rather
than a reading exercise:

* no module under ``render/`` reads a **shape**-stage parameter -- renderers
  take a ``ResolvedGlyph`` and role slices, which is what f1 already pins;
* no module under ``resolver/`` reads a **presentation**-stage parameter
  except through :mod:`phene_type.resolver.bridge`, the one module that exposes
  the two named crossings;
* every registry and class-table entry carries a ``stage:`` -- enforced by the
  loader, so an untagged entry never reaches here at all.

One exemption, **stated by name and not inferred**: the resolver's verbatim
copy of the parameter environment into ``StyleSlice`` is how presentation
values *reach* renderers.  It is plumbing, not consumption.

The behavioural half lives in the suite, because it needs two resolved
genomes: two genomes differing only in a **bridge-free presentation**
parameter produce byte-identical SKELETONS (segments, counters, node
positions).  Bridge parameters get no behavioural identity claim -- their
crossings are declared, documented and grep-guarded, and asserting a precise
diff shape for them is not something the review could verify.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator, Mapping

from phene_type.model.description import ParamRegistry
from phene_type.model.errors import Diagnostic

__all__ = [
    "BRIDGE_FREE_PRESENTATION",
    "EXEMPT_PLUMBING",
    "check_stage_isolation",
    "reads_in",
    "stage_table",
]

#: §5.2's enumerated bridge-free presentation set -- F12's behavioural test
#: population.  Small on purpose: it is what the resolver provably never
#: consumes, and the honest statement is that most presentation parameters
#: today are bridge parameters.
BRIDGE_FREE_PRESENTATION = ("spine.cusp", "junction.taper",
                            "junction.taper_extent", "junction.ink_trap")

#: The named plumbing exemption (§5.3): a verbatim copy of the environment is
#: not a consumption of it.  Keyed by module, valued by the marker that has to
#: appear on the line for the exemption to apply.
EXEMPT_PLUMBING: Mapping[str, tuple[str, ...]] = {
    "resolve.py": ("StyleSlice", "role_style(", 'glyph.environment["junction"]'),
}
#: The one module allowed to read presentation parameters inside ``resolver/``.
BRIDGE_MODULE = "bridge.py"

#: ``environment["role"]["param"]`` / ``params["role"]["param"]``.
_QUALIFIED = re.compile(r'\[\s*"(\w+)"\s*\]\s*\[\s*"(\w+)"\s*\]')
#: ``slice.get("param"`` -- the role names itself on this line or just above.
_GET = re.compile(r'\.get\(\s*"(\w+)"')
_ROLE_MENTION = re.compile(r'"(\w+)"')


def stage_table(registry: ParamRegistry) -> dict[tuple[str, str], tuple[str, str | None]]:
    """``(role, param) -> (stage, bridge)`` for every registry entry."""
    out: dict[tuple[str, str], tuple[str, str | None]] = {}
    for role, entries in registry.params.items():
        for name, spec in entries.items():
            out[(role, name)] = (spec.stage, spec.bridge)
    for name, table in registry.classtables.items():
        out[("classtables", name)] = (table.stage, table.bridge)
    return out


def reads_in(path: Path, table: Mapping[tuple[str, str], tuple[str, str | None]]
             ) -> Iterator[tuple[int, str, str]]:
    """``(line number, role, param)`` for every registry read in one module."""
    lines = path.read_text(encoding="utf-8").splitlines()
    for index, line in enumerate(lines):
        for role, param in _QUALIFIED.findall(line):
            if (role, param) in table:
                yield index + 1, role, param
        for param in _GET.findall(line):
            window = " ".join(lines[max(0, index - 2):index + 1])
            for role in _ROLE_MENTION.findall(window):
                if (role, param) in table:
                    yield index + 1, role, param
                    break


def _exempt(path: Path, line: str) -> bool:
    markers = EXEMPT_PLUMBING.get(path.name, ())
    return any(marker in line for marker in markers)


def check_stage_isolation(registry: ParamRegistry, package: Path, *,
                          gate: bool = True) -> tuple[Diagnostic, ...]:
    """F12's grep half, as diagnostics."""
    severity = "error" if gate else "warning"
    table = stage_table(registry)
    out: list[Diagnostic] = []

    for path in sorted((package / "render").glob("*.py")):
        text = path.read_text(encoding="utf-8").splitlines()
        for number, role, param in reads_in(path, table):
            if table[(role, param)][0] != "shape":
                continue
            out.append(Diagnostic(
                severity, "stage-shape-read-in-render",
                f"render/{path.name}:{number}",
                f"${role}.{param} is a SHAPE-stage parameter; a renderer takes "
                f"a ResolvedGlyph and its role slices, never the shape stage's "
                f"own inputs (§5.3)"))
        del text

    for path in sorted((package / "resolver").glob("*.py")):
        if path.name == BRIDGE_MODULE:
            continue                # the accessor IS the crossing
        lines = path.read_text(encoding="utf-8").splitlines()
        for number, role, param in reads_in(path, table):
            stage, bridge = table[(role, param)]
            if stage != "presentation":
                continue
            if _exempt(path, lines[number - 1]):
                continue            # §5.3's named plumbing exemption
            out.append(Diagnostic(
                severity, "stage-presentation-read-in-resolver",
                f"resolver/{path.name}:{number}",
                f"${role}.{param} is a PRESENTATION-stage parameter on the "
                f"{bridge or 'no'} bridge; the resolver reads it through "
                f"phene_type.resolver.bridge or not at all -- growing the bridge "
                f"list is a spec edit, not a convenience (§5.3)"))

    for (role, param), (stage, bridge) in sorted(table.items()):
        if bridge is not None and stage == "presentation" and \
                f"{role}.{param}" in BRIDGE_FREE_PRESENTATION:
            out.append(Diagnostic(
                severity, "stage-bridge-contradiction", f"params.yaml/{role}/{param}",
                f"${role}.{param} is enumerated bridge-free but declares "
                f"bridge: {bridge}"))
    return tuple(out)
