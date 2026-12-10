"""Errors and diagnostics shared by the loader, the validator and the resolver.

Every failure the description pipeline can produce is one of these.  The
loader raises :class:`SchemaError` for anything wrong with the *shape* of a
YAML file (unknown key, duplicate key, wrong type, missing required field);
:class:`ValidationError` carries the DESCRIPTION-SPEC §10 rule failures, which
are collected as :class:`Diagnostic` records so one run reports every problem
rather than the first; :class:`ResolveError` is raised when a description that
validated cannot be turned into geometry.

Warnings (DESCRIPTION-SPEC §3.2 loop projection, §5.1.4 aperture clamp) are
:class:`Diagnostic` records with ``severity == "warning"``; they never raise.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "Diagnostic",
    "ResolveError",
    "SchemaError",
    "UnimplementedConstruct",
    "PheneTypeError",
    "ValidationError",
    "format_diagnostics",
]


class PheneTypeError(Exception):
    """Base class for every error raised by the description pipeline."""


class SchemaError(PheneTypeError):
    """A YAML file is not a well-formed description/genome/registry file."""


class ValidationError(PheneTypeError):
    """One or more DESCRIPTION-SPEC §10 rules failed.

    ``diagnostics`` holds every failure found in the run, error-severity ones
    first; ``str(exc)`` is the joined report.
    """

    def __init__(self, diagnostics: tuple["Diagnostic", ...]) -> None:
        self.diagnostics = tuple(diagnostics)
        super().__init__(format_diagnostics(self.diagnostics))


class ResolveError(PheneTypeError):
    """A valid description could not be converted to geometry."""


class UnimplementedConstruct(ResolveError):
    """A v2 construct parsed and validated, but its resolver stage is unbuilt.

    v2 lands construct-by-construct: a construct has a schema, a typed model
    and its static rules before it has geometry.  A corpus file that *uses* a
    construct whose batch has not landed must fail loudly and say which batch
    it is waiting for -- never resolve it approximately and never ignore
    it.
    """

    def __init__(self, construct: str, batch: int, where: str = "") -> None:
        self.construct = construct
        self.batch = batch
        self.where = where
        location = f"{where}: " if where else ""
        super().__init__(f"{location}the v2 construct {construct!r} parses and "
                         f"validates but has no resolver semantics yet -- it "
                         f"lands in migration batch {batch}")


@dataclass(frozen=True, order=True)
class Diagnostic:
    """One validation finding.

    ``severity`` is ``"error"`` or ``"warning"``; ``code`` is a stable
    machine-readable rule id (tests match on it); ``where`` locates the finding
    (``"n/plain/edges/arch"``); ``message`` is the human sentence.
    """

    severity: str
    code: str
    where: str
    message: str

    def __str__(self) -> str:
        return f"[{self.severity}] {self.code} at {self.where}: {self.message}"


def format_diagnostics(diagnostics: tuple[Diagnostic, ...]) -> str:
    """Render diagnostics as one multi-line report, errors first."""
    ordered = sorted(diagnostics, key=lambda d: (d.severity != "error", d.code, d.where))
    return "\n".join(str(d) for d in ordered)
