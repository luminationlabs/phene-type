"""The observation ledger's typed rows (§1).

v2 made every number carry its kind of truth; v2.1 finishes the thought by
moving the numbers themselves out of the essence layer.  A description states
structure and *references* a row of ``observations/observed.yaml``
(relocated out of the corpus by BOUNDARIES §2.3); this module is the row.

Five kinds (§1.2), and what separates them:

``universal``
    a numeric fact every observed face draws -- verdict INVARIANT, checked
    against the bound artifact's mean and tolerance.
``norm``
    a class-indexed numeric fact -- verdict BANDED, genome-indexed, resolved
    where class tables resolve (§1.4).
``control``
    the **authored** value that renders a measured fact.  It
    names its target with ``aims_at:`` and is deliberately *never* value-
    checked against it: an arc peaks below its control.
``neutral``
    a declared DOF's neutral default.  Checked on existence, verdict (FREE)
    and subject only -- never on value (B5): a FREE quantity's neutral is a
    house choice, and tolerance-checking it would make observation gate style.
``seed``
    an honest unmeasured value, on the 0.05 grid, pre-registering in
    ``settles:`` the name of the probe that would settle it (§1.5).

There is no sixth kind: ``sample`` is retired (FACT3-RETIREMENT §7.4), its
rows measured into the population as ``universal``, ``norm`` and ``neutral``.
Its gate outlives it, generalised: :func:`the loader's ledger-names-a-face
<phene_type.schema.observed._check_no_face_named>` refuses a face name in ANY
row's prose, which is what keeps the references minimal.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Mapping

__all__ = [
    "LEDGER_PRECISION",
    "MEASURED_KINDS",
    "references",
    "OBSERVATION_KINDS",
    "Ledger",
    "NOT_TRIED",
    "Observation",
    "Origin",
    "Refusal",
    "SEED_GRID",
    "ledger_round",
    "numbers_in",
    "on_seed_grid",
]

def references() -> tuple[str, ...]:
    """Every name a POPULATION face answers to -- the gate's alphabet.

The gate refuses **any** face of the population, read from the manifest
    (:mod:`phene_type.model.population`), rather than a named few: the reason
    a row must not name a face has nothing to do with which face it is.

    Empty when the manifest is not installed, which is the honest answer for
    an environment that has no population at all -- but the manifest ships in
    the wheel precisely so that this does not happen (``pyproject.toml``).
    """
    from phene_type.model.population import face_names

    return face_names()



#: The closed set of row kinds (§1.2).  ``sample`` is retired.
OBSERVATION_KINDS = ("universal", "norm", "control", "neutral", "seed")
#: The kinds a ``observed(...)`` citation may draw from (§1.3 item 2).
MEASURED_KINDS = ("universal", "norm")
#: §1.1's ledger vocabulary rule: a seed's value is on the 0.05 grid.
SEED_GRID = 0.05

#: **The ledger's precision rule**, stated
#: once and used by every value the ledger computes rather than types: a value
#: read from a population row, or derived by an expression over population
#: rows, is that number rounded to **three decimal places**.
#:
#: Three, and not more, because three is the precision the ledger's own rows
#: were authored at when they were copied from the artifact by hand -- 67 of
#: the 103 neutrals reproduce exactly at three and would move at four -- and
#: not fewer, because two loses a third of them.  It is a METHODOLOGY
#: CONSTANT: authored, declared once, with a
#: reason -- and this assignment, with this comment, is the declaration.
LEDGER_PRECISION = 3


def ledger_round(value: float) -> float:
    """A population number at the ledger's own precision (:data:`LEDGER_PRECISION`)."""
    return round(float(value), LEDGER_PRECISION)

#: A numeric token of a record string.  The sign binds only where a ``-``
#: cannot be a range dash: "0.919-0.937" cites two positive measurements, not
#: one negative one.
_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?")


def on_seed_grid(value: float, tolerance: float = 1e-9) -> bool:
    """Is a seed value on §1.1's 0.05 lattice?"""
    return abs(value / SEED_GRID - round(value / SEED_GRID)) <= tolerance


def numbers_in(text: str) -> tuple[float, ...]:
    """Every numeric token of a ``record:`` string, in order.

    The readings are the range and the ``record:`` is prose (v2.3 §5.3), so
    this is for callers that want a record's numbers, not a check on one.
    """
    return tuple(float(match.group()) for match in _NUMBER.finditer(text))


@dataclass(frozen=True)
class Origin:
    """Where a joined value came from: the ledger row that carried it.

    The join (§1.4) inlines a row's value into the very ``PlacementValue`` /
    ``Tunable`` the resolver consumes today, so the engine sees the number it
    always saw.  This is the provenance that rides along, for lint, F5, F10
    and the prose renderer.
    """

    key: str
    kind: str
    #: the reference as authored -- ``observed(B_upper_over_lower, domain: ...)``
    source: str = ""

    def __str__(self) -> str:
        return self.source or f"{self.kind}({self.key})"


@dataclass(frozen=True)
class Refusal:
    """What was read for an authored quantity, and what refused it.

    The structured replacement for the ledger's retired ``provenance:`` prose.
    It is allowed on exactly the rows whose value an AGENT CHOSE -- every
    ``seed``, and a ``control`` with no ``derive:`` -- because it is the only
    place a chosen number can say why it is still chosen.  A row the
    population supplies is its own provenance and may not carry one.

    ``row``/``read`` are ``None`` where the refusal happened before any row
    landed: nothing was measured, or what was measured never entered the
    artifact.  Exactly one of ``gate`` and ``reason`` is set -- ``gate`` when a
    bar the tree can re-run refused it (a tier bar, a probe's own control, a
    hygiene error on a build), ``reason`` for a ground no bar states (a false
    derivation, a form the population does not draw, not yet tried).
    """

    #: The measure that was read, or ``None`` for ``row: none``.
    row: str | None = None
    #: The population's reading of :attr:`row`, or ``None`` for ``read: none``.
    read: float | None = None
    #: The bar that refused it, where a bar did.
    gate: str | None = None
    #: The ground that refused it, where no bar states one.
    reason: str | None = None

    @property
    def what(self) -> str:
        """The refusal's own words, whichever key carried them."""
        return self.gate or self.reason or ""

    @property
    def tried(self) -> bool:
        """Has this quantity actually been put to the population?"""
        return not (self.row is None and self.reason == NOT_TRIED)

    def __str__(self) -> str:
        head = (f"{self.row} read {self.read}" if self.row
                else (f"no row, read {self.read}" if self.read is not None
                      else "no row read"))
        return f"{head}; {'gate' if self.gate else 'reason'}: {self.what}"


#: The one reserved ``reason:`` a refusal may state: the quantity has not been
#: put to the population at all.  Lint's ``untried`` column counts it.
NOT_TRIED = "not yet tried"


@dataclass(frozen=True)
class Observation:
    """One ledger row: one quantity, one subject, one kind."""

    key: str
    kind: str
    value: float | None = None
    #: ``norm`` rows only: the per-class columns (§1.4).
    columns: Mapping[str, float] = field(default_factory=dict)
    #: ``seed`` rows: the pre-registered probe that would settle it (§1.5).
    settles: str | None = None
    #: What was measured, in prose, for the reader.  The retired ``sample``
    #: kind was its only writer; the field survives because
    #: ``ledger-names-a-face`` is stated over it (FACT3-RETIREMENT §3.1, §7.3).
    record: str | None = None
    #: ``control`` rows: the measurement this control renders.
    aims_at: str | None = None
    #: The structured refusal an AUTHORED row carries: what was read for
    #: this quantity and what refused it.  ``None`` on every row whose value
    #: the population supplies, where it is a load error to state one.
    refused: "Refusal | None" = None
    #: Where a declaration's unit differs from the keyed measure's.
    as_note: str | None = None
    #: Why a zero-spread range is legitimate (§5.3 R4).  Retired with the
    #: ``sample`` kind and kept for the same reason ``record`` is: the
    #: face-name gate is stated over it.
    degenerate: str | None = None
    #: §0.4/§1.1: a ``near:`` projection-input seed.  Its value selects which
    #: crossing of another edge a node roots at, so its precision belongs to
    #: that curve rather than to the author, and the seed-grid rule -- a
    #: vocabulary rule about authored coarse choices -- does not bind it.
    #: Flagged and reported separately; §12's ``on()`` tightening is the
    #: follow-up that would retire the whole family.
    projection: bool = False

    # -- values the ledger COMPUTES rather than types --

    #: ``control`` rows: the expression over population rows that produces
    #: this control's value, as authored.  Evaluated at load time.
    derive: str | None = None
    #: The number :attr:`derive` evaluates to, at the ledger's precision.
    #: ``None`` when the row carries no ``derive:``.
    derived_value: float | None = None
    #: The number the FILE typed, where it typed one.  ``None`` on a row-read
    #: neutral and on a control whose ``derive:`` alone carries the value; it
    #: is what separates "the ledger states this" from "the ledger computes
    #: this", and lint counts the two.
    authored_value: float | None = None
    #: A ``neutral`` with no ``value:``: the number is the population row's
    #: own mean at :data:`LEDGER_PRECISION`, read from the bound artifact at
    #: load time.  Nothing about it is in this file but its key.
    row_read: bool = False
    #: Why a row that could have been computed states a number instead.  Only
    #: a ``control`` may use it, and only for the one case a probe can never
    #: close: the correction term is a GENOME dial or a frame limit, so the
    #: number belongs to the generated-genome step (decision 3), not here.
    reason: str | None = None
    #: The probe that would make this row computable, named before it is
    #: measured (§1.5's pre-registration policy, applied to the derivation
    #: queue).  A row carrying one is *prose-derived-pending*: rule 7 admits
    #: its typed value only while the probe is outstanding, and lint counts
    #: the column down.
    pending: str | None = None

    @property
    def subject_prefix(self) -> str:
        return self.key.split("_", 1)[0]

    @property
    def authored(self) -> bool:
        """Did an AGENT choose this number? (The `refused:` domain.)

        Every ``seed``, and every ``control`` with no ``derive:``.  A
        ``universal``, a ``norm``, a ``neutral`` and a derived ``control`` all
        take their number from the population, so there is nothing for a
        refusal to be about.
        """
        return self.kind == "seed" or (self.kind == "control"
                                       and self.derive is None)

    @property
    def computed(self) -> bool:
        """Is this row's shipped value read or derived rather than typed?"""
        return self.row_read or (self.derive is not None
                                 and self.authored_value is None)

    @property
    def derive_disagrees(self) -> bool:
        """A control that carries BOTH a ``derive:`` and its own ``value:``.

        The deliberate shape of a discrepancy: the expression the row's
        ``as:`` note describes does not reproduce the number that shipped, so
        both are kept, the typed one still steers the geometry, and lint names
        the row.
        """
        return (self.derive is not None and self.authored_value is not None
                and self.derived_value is not None
                and abs(self.authored_value - self.derived_value) > 1e-9)


class Ledger:
    """The parsed ledger, plus the consumer record F11 audits.

    Consumption is recorded by the join, which is the only reader: a row no
    description references is an ``orphan-observation`` and a reference to no
    row is an ``unknown-observation`` (§1.2).
    """

    def __init__(self, rows: Mapping[str, Observation] | None = None,
                 source: str = "") -> None:
        self.rows: dict[str, Observation] = dict(rows or {})
        self.source = source
        #: key -> the sites that referenced it (glyph-qualified where known).
        self.consumers: dict[str, list[str]] = {}

    def __contains__(self, key: object) -> bool:
        return key in self.rows

    def __len__(self) -> int:
        return len(self.rows)

    def get(self, key: str) -> Observation | None:
        return self.rows.get(key)

    def record_use(self, key: str, where: str) -> None:
        self.consumers.setdefault(key, []).append(where)

    def orphans(self) -> tuple[str, ...]:
        return tuple(sorted(key for key in self.rows if key not in self.consumers))

    def by_kind(self) -> dict[str, int]:
        counts: dict[str, int] = {kind: 0 for kind in OBSERVATION_KINDS}
        for row in self.rows.values():
            counts[row.kind] = counts.get(row.kind, 0) + 1
        return counts

    def row_read_neutrals(self) -> tuple[str, ...]:
        """Neutrals whose value is the population row's, read at load time."""
        return tuple(sorted(key for key, row in self.rows.items()
                            if row.kind == "neutral" and row.row_read))

    def valued_neutrals(self) -> tuple[str, ...]:
        """Neutrals that still state a number, each with its own reason."""
        return tuple(sorted(key for key, row in self.rows.items()
                            if row.kind == "neutral" and not row.row_read))

    def derived_controls(self) -> tuple[str, ...]:
        """Controls whose value is an expression over population rows."""
        return tuple(sorted(key for key, row in self.rows.items()
                            if row.kind == "control" and row.computed))

    def house_controls(self) -> tuple[str, ...]:
        """Controls with no arithmetic relation to any row: house numbers."""
        return tuple(sorted(key for key, row in self.rows.items()
                            if row.kind == "control" and row.derive is None))

    def pending_rows(self) -> tuple[str, ...]:
        """Rows still stating a number, each naming the probe that closes it."""
        return tuple(sorted(key for key, row in self.rows.items()
                            if row.pending))

    def genome_owed_controls(self) -> tuple[str, ...]:
        """Controls whose correction is a genome dial or a frame limit."""
        return tuple(sorted(key for key, row in self.rows.items()
                            if row.kind == "control" and row.derive is None
                            and not row.pending))

    def authored_rows(self) -> tuple[str, ...]:
        """Every row whose value an agent chose."""
        return tuple(sorted(key for key, row in self.rows.items()
                            if row.authored))

    def refused_rows(self) -> tuple[str, ...]:
        """Authored rows carrying a recorded refusal -- something was tried."""
        return tuple(sorted(key for key, row in self.rows.items()
                            if row.authored and row.refused is not None
                            and row.refused.tried))

    def untried_rows(self) -> tuple[str, ...]:
        """Authored rows never put to the population.

        Both shapes count: a row with no ``refused:`` at all, and one stating
        the reserved :data:`NOT_TRIED` reason.  The second is what the
        migration writes, because a missing key says nothing about whether
        anyone looked.
        """
        return tuple(sorted(key for key, row in self.rows.items()
                            if row.authored and (row.refused is None
                                                 or not row.refused.tried)))

    def derive_discrepancies(self) -> tuple[str, ...]:
        """Controls whose ``derive:`` does not reproduce their ``value:``."""
        return tuple(sorted(key for key, row in self.rows.items()
                            if row.derive_disagrees))
