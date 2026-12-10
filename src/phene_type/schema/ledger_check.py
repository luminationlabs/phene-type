"""F11 -- observation-ledger integrity.

The ledger's *shape* rules -- required fields, the seed grid,
``ledger-names-a-face``, ``aims_at:`` well-formedness -- are load
errors and live in
:mod:`phene_type.schema.observed`, because a malformed row must not reach the
model at all.  What lives here is everything that needs the corpus, the bound
verdicts artifact, or both:

* ``unknown-observation`` -- a reference to no row (a load error for the
  placement forms; checked here for the block-level warrant forms);
* ``orphan-observation`` -- a row no description consumes;
* ``observation-subject-mismatch`` -- a row read from outside its subject
  glyph.  One row may have several consumers *within* its subject; cross-
  subject consumption is refused (the E/F case stays two rows);
* the **per-kind** F5 dimensions of §1.2's table.  ``neutral`` rows are
  checked on existence + verdict + subject only, **never on value** (B5): a
  FREE quantity's neutral is a genome choice, and tolerance-checking it would
  make observation gate style -- nine of twenty-one prospective rows would
  otherwise go red;
* ``observation-control-target`` -- a control's ``aims_at:`` must name a real
  measure, i.e. a row of the bound verdicts artifact.  (``sample`` rows are
  retired, FACT3-RETIREMENT §7.3, so every control aims at the population.)
  There is deliberately
  **no** check comparing a control's value with its target's: a control is
  system-calibration, legitimately different from what it renders (B1);
* ``settled-seed-unresolved`` -- a seed whose pre-registered probe exists in
  the bound artifact.  **Report-only, permanently**: it is a to-do marker,
  not a failure;
* the unmeasured-row count against its committed baseline (§8): the marks
  debt, conserved and honest.
"""

from __future__ import annotations

from typing import Iterator, Mapping, Sequence

from phene_type.model.description import Corpus
from phene_type.model.errors import Diagnostic
from phene_type.model.observations import Ledger, Observation
from phene_type.schema.evidence_check import (
    DEMOTION_PROTOCOL,
    WideCorpus,
    citations,
    load_wide,
    subject_of,
)

__all__ = [
    "UNMEASURED_BASELINE",
    "check_ledger",
    "disabled_alternates",
    "ledger_census",
    "parked_rows",
    "unmeasured_rows",
]

#: §8's committed baseline: the ledger's ``seed`` rows -- the corpus's
#: honestly unmeasured share.  **Must not grow.**
#:
#: It is a ceiling, not a target: it may only fall, and a seed leaves the
#: column by being MEASURED -- a probe lands, §1.5's ladder re-kinds the row,
#: and the ceiling drops with it.  A row may only be added deliberately,
#: because a seed's warrant is a guess and admitting one without scrutiny is
#: how the column would quietly grow.
#:
#: A FREE row need only STATE the quantity, not ISOLATE it: a population mean
#: is strictly better than a guess even where the spread is wide.  The
#: isolation test stays for CONTROLS, which have a construction to defend.
#: A seed that a probe measured but could not close carries the number that
#: refused it, and why, in its own structured ``refused:`` line.
#:
#: A seed that only a ``disabled: true`` alternate reads is PARKED, not
#: closed -- the row keeps its value, its kind and its ``refused:`` line, and
#: the column stops counting it, because a form no face in the reference
#: population draws is not a debt the corpus can pay by measuring.
#:
#: The column's fourth exit, and the only one that is neither a measurement
#: nor a parking, is a number that was **never a degree of freedom**: the
#: crossing seeds spelled meeting positions, each a point on a ring with one
#: degree of freedom, in two numbers apiece, and the second number of each
#: pair was an ordering hint that is gone with the `near:` construct that
#: carried it.  None of those meetings closed -- the junction-angle probe's
#: own control refused every one -- so what left the column there is the
#: over-statement and not the debt.
#:
#: 11 -> 9 (2026-11-23): the six's and the nine's end heights closed on the
#: rows that read where each free stroke ends (``measure_terminal_end``).
#:
#: 9 -> 8 (2026-12-02): ``r_arm_height`` left with its last consumer.  The
#: r's arm end is no longer placed at a height of its own: it is cut where
#: the crown's quadrant, continued with the same semi-axes, reaches the right
#: limit (DESCRIPTION-SPEC §3.1, an onward end's ``solve``).
UNMEASURED_BASELINE = 8

#: §1.2's per-kind verdict requirement.  ``control`` and ``seed`` rows name no
#: wide-corpus row and take none.
_REQUIRED_VERDICT: Mapping[str, str] = {
    "universal": "INVARIANT", "norm": "BANDED", "neutral": "FREE",
}


def disabled_alternates(corpus: Corpus | None) -> tuple[tuple[str, str], ...]:
    """``(glyph, alternate)`` for every alternate marked ``disabled: true``."""
    if corpus is None:
        return ()
    return tuple(sorted(
        (name, alternate_name)
        for name, letter in corpus.characters.items()
        for alternate_name, alternate in letter.alternates.items()
        if getattr(alternate, "disabled", False)))


def _seed_keys_of(alternate) -> set[str]:
    """The ledger ``seed`` rows one alternate's placements read."""
    from phene_type.schema.validate_constructs import walk_placements

    keys: set[str] = set()
    for _, value in walk_placements(alternate):
        for holder in (value, getattr(value, "form", None)):
            origin = getattr(holder, "origin", None)
            if origin is not None and getattr(origin, "kind", None) == "seed":
                keys.add(origin.key)
    return keys


def parked_rows(corpus: Corpus | None) -> tuple[str, ...]:
    """Seed rows read ONLY by ``disabled: true`` alternates.

    A parked row is not a closed row.  It keeps its value, its kind and the
    ``refused:`` line that says what refused it; what changes is that the corpus
    stops carrying it as an unmeasured debt, because the form it places is
    one the reference population does not draw and no genome may select.
    The "only" matters: a seed a live alternate also reads is still the
    corpus's to pay, however many parked forms happen to share it.
    """
    if corpus is None:
        return ()
    parked: set[str] = set()
    live: set[str] = set()
    for _, letter in sorted(corpus.characters.items()):
        for _, alternate in sorted(letter.alternates.items()):
            target = parked if getattr(alternate, "disabled", False) else live
            target |= _seed_keys_of(alternate)
    return tuple(sorted(parked - live))


def unmeasured_rows(ledger: Ledger, corpus: "Corpus | None" = None
                    ) -> tuple[str, ...]:
    """Seeds plus provisional-keyed neutrals: the corpus's unmeasured share.

    With a *corpus* in hand the seeds parked on a ``disabled: true`` alternate
    are excluded; without one the raw ledger count is returned, which is what
    a caller holding only the ledger can honestly say.
    """
    parked = set(parked_rows(corpus))
    return tuple(sorted(key for key, row in ledger.rows.items()
                        if row.kind == "seed" and key not in parked))


def ledger_census(ledger: Ledger, corpus: "Corpus | None" = None
                  ) -> dict[str, int]:
    counts = ledger.by_kind()
    counts["rows"] = len(ledger)
    counts["unmeasured"] = len(unmeasured_rows(ledger, corpus))
    counts["parked"] = len(parked_rows(corpus))
    counts["disabled_alternates"] = len(disabled_alternates(corpus))
    #: How many of the ledger's numbers are COMPUTED.
    counts["row_read"] = len(ledger.row_read_neutrals())
    counts["valued_neutrals"] = len(ledger.valued_neutrals())
    counts["derived"] = len(ledger.derived_controls())
    counts["house"] = len(ledger.house_controls())
    counts["discrepant"] = len(ledger.derive_discrepancies())
    return counts


def _warrant_references(corpus: Corpus) -> Iterator[tuple[str, str, str, str]]:
    """``(glyph, where, kind, key)`` for every block-level ledger warrant.

    §1.3: the value-free ``universal(<key>)`` names a ledger row rather than
    inlining its payload.  ``sample(<row-key>)`` did too, and went with the
    kind (FACT3-RETIREMENT §7.3); the head survives in the evidence grammar
    only as ``sample("<prose>")``, which names no row and warrants nothing
    here.

    The walk reads the **authored** body only, exactly as F6's does (§8.0's
    counting rule, ledger 19): a generated element restates its source's
    warrant, and charging S with reading s's row would make the subject rule
    fire on inheritance rather than on a citation.  S's own file authors two
    override warrants and they are counted; the ones it inherits are not.
    """
    ledger: Ledger = getattr(corpus, "observations", None) or Ledger()
    generated = {f"{name}/{alternate_name}/{prefix}"
                 for name, letter in corpus.characters.items()
                 for alternate_name, alternate in letter.alternates.items()
                 for prefix in alternate.generated}
    for citation in citations(corpus):
        tag = citation.evidence
        where = citation.where
        if any(where.startswith(prefix) for prefix in generated):
            continue
        if tag.kind == "universal" and tag.value is None and tag.measure:
            yield citation.glyph or "", where, "universal", tag.measure
        elif (tag.kind == "free" and tag.measure
              and getattr(ledger.get(tag.measure), "kind", None) == "neutral"):
            # FACT3-RETIREMENT §7.1: a block warrant may cite a FREE population
            # row, and after the sample retirement three of them do (S's two
            # construction overrides and s's mirrored side).  Where that row is
            # also in the ledger -- as the neutral the population's answer
            # became -- the warrant CONSUMES it, exactly as the sample warrant
            # it replaces consumed the sample row.  A free() tag naming no
            # neutral row is the ordinary admission citation, checked by F5 and
            # joined by the declaration it gates, so it yields nothing here.
            yield citation.glyph or "", where, "free", tag.measure


def check_ledger(corpus: Corpus, wide: WideCorpus | None = None, *,
                 baseline: int | None = UNMEASURED_BASELINE,
                 gate_baseline: bool = False) -> tuple[Diagnostic, ...]:
    """F11, as diagnostics."""
    ledger: Ledger | None = getattr(corpus, "observations", None)
    if ledger is None:
        return ()
    if wide is None:
        wide = load_wide()
    out: list[Diagnostic] = []
    glyphs = sorted(corpus.characters)
    consumers: dict[str, list[str]] = {key: list(value) for key, value
                                       in ledger.consumers.items()}

    # block-level warrants: existence, kind, and their own consumption record
    for glyph, where, head, key in _warrant_references(corpus):
        row = ledger.get(key)
        if row is None:
            continue
        expected = {"universal": "universal", "free": "neutral"}[head]
        if row.kind != expected:
            out.append(Diagnostic(
                "error", "observation-kind-mismatch", where,
                f"{head}({key}) requires a {expected} row; {key} is kind "
                f"{row.kind!r}"))
        consumers.setdefault(key, []).append(f"{glyph}/{where}")

    # A control's ``aims_at:`` consumes the row it names: the measurement is
    # in the ledger precisely so the control can point at it (§6.4's worked
    # example), and it reaches the description through the control.
    for key, row in sorted(ledger.rows.items()):
        if row.kind == "control" and row.aims_at in ledger.rows:
            consumers.setdefault(row.aims_at, []).append(
                f"{subject_of(key, glyphs) or ''}/aims_at:{key}")

    for key, row in sorted(ledger.rows.items()):
        used = consumers.get(key, ())
        if not used:
            out.append(Diagnostic(
                "error", "orphan-observation", f"observed.yaml/{key}",
                f"no description references {key}; a row with no consumer is "
                f"a number the corpus does not use (§1.2)"))
        _check_subject(key, row, used, glyphs, out)
        _check_verdict(key, row, wide, out)
        _check_control(key, row, wide, out)
        _check_derive(key, row, out)
        _check_seed(key, row, wide, out)

    count = len(unmeasured_rows(ledger, corpus))
    if baseline is not None and count > baseline:
        out.append(Diagnostic(
            "error" if gate_baseline else "warning", "unmeasured-rows-grew",
            "observed.yaml",
            f"{count} unmeasured ledger row(s) against a committed baseline of "
            f"{baseline}; the marks debt is conserved, never grown (§8)"))
    return tuple(sorted(out))


def _check_subject(key: str, row: Observation, used: Sequence[str],
                   glyphs: Sequence[str], out: list[Diagnostic]) -> None:
    subject = subject_of(key, glyphs)
    if subject is None:
        return              # e.g. e_aperture_over_x_height: no single prefix
    for site in used:
        glyph = site.split("/", 1)[0]
        if glyph == "params.yaml":
            # A REGISTRY consumer, not a letter.  The subject dimension
            # does not bind for a registry citation -- ``citations()`` says so
            # in the same words for F5's side of the same rule (§6.1: "a
            # registry entry cites its subjects once and has no asserting
            # glyph") -- and a class table is precisely the case the exemption
            # exists for: `b_crown_offset_over_ink_width` is measured on b and
            # consumed by every bowl that takes the step, which is why it is a
            # house quantity in the registry and not a DOF on b.
            continue
        if glyph and glyph != subject:
            out.append(Diagnostic(
                "error", "observation-subject-mismatch", site,
                f"{glyph} reads {key}, which is {subject}'s row; one row, one "
                f"quantity, one subject -- cross-subject consumption is "
                f"refused (§1.2)"))


def _check_verdict(key: str, row: Observation, wide: WideCorpus,
                   out: list[Diagnostic]) -> None:
    required = _REQUIRED_VERDICT.get(row.kind)
    if required is None:
        return
    entry = wide.row(key)
    if entry is None:
        if row.kind == "neutral":
            # §1.5: an unprobed neutral pre-registers its key; the probe does
            # not exist yet and the row is honest about it.
            return
        out.append(Diagnostic(
            "error", "observation-unknown-measure", f"observed.yaml/{key}",
            f"a {row.kind} row keys a wide-corpus measure; {key} names no row "
            f"of the bound artifact (§1.2)"))
        return
    verdict = str(entry.get("verdict", ""))
    if verdict != required:
        # §3.3: a row whose verdict has moved is a STEERING finding, and the
        # triage class says what kind of finding it is -- steering, not
        # identity -- without exempting it from a signature.
        out.append(Diagnostic(
            "error", "steering-update", f"observed.yaml/{key}",
            f"a {row.kind} row requires a {required} verdict; the wide corpus "
            f"says {verdict}.  " + DEMOTION_PROTOCOL))
        return
    if row.kind == "neutral":
        return              # B5: a neutral is NEVER value-checked
    if row.kind == "norm":
        # A norm row carries no scalar: its value is one column per style
        # class, so the value dimension is checked column by column against
        # that class's own mean.  The grand mean would be the wrong datum --
        # a BANDED quantity is exactly one whose classes disagree.
        classes = entry.get("classes")
        tolerance = entry.get("tol")
        for name, value in sorted(row.columns.items()):
            column = classes.get(name) if isinstance(classes, dict) else None
            mean = column.get("mean") if isinstance(column, dict) else None
            if mean is None:
                out.append(Diagnostic(
                    "error", "observation-unknown-class-row",
                    f"observed.yaml/{key}",
                    f"{key} carries a {name!r} column and the wide corpus has "
                    f"no {name!r} row for it"))
            elif (isinstance(tolerance, (int, float))
                  and abs(float(value) - float(mean)) > float(tolerance)):
                out.append(Diagnostic(
                    "error", "observation-value-out-of-tolerance",
                    f"observed.yaml/{key}",
                    f"{key}'s {name} column carries {value} but that class "
                    f"measures {float(mean):.4f} +/- {float(tolerance)}"))
        return
    mean, tolerance = entry.get("mean"), entry.get("tol")
    if (row.value is not None and isinstance(mean, (int, float))
            and isinstance(tolerance, (int, float))):
        deviation = abs(float(row.value) - float(mean))
        if deviation > float(tolerance):
            out.append(Diagnostic(
                "error", "observation-value-out-of-tolerance",
                f"observed.yaml/{key}",
                f"{key} carries {row.value} but measures {float(mean):.4f} "
                f"+/- {float(tolerance)} (off by {deviation:.4f})"))


def _check_control(key: str, row: Observation, wide: WideCorpus,
                   out: list[Diagnostic]) -> None:
    if row.kind != "control":
        return
    target = row.aims_at or ""
    if wide.row(target) is None:
        out.append(Diagnostic(
            "error", "observation-control-target", f"observed.yaml/{key}",
            f"aims_at: {target} names no wide-corpus measure; a control "
            f"renders something recorded"))


def _check_derive(key: str, row: Observation, out: list[Diagnostic]) -> None:
    """``control-derive-disagrees`` -- the discrepancy shape.

    A control that carries BOTH a ``derive:`` and its own ``value:`` is a row
    where the expression the row's ``as:`` note describes does not reproduce
    the number that shipped.  The typed number is what steers geometry -- a
    value never moves because an expression was written down -- so this is a
    **warning** and never an error: the row is
    honest, it is just not yet closed.
    """
    if not row.derive_disagrees:
        return
    out.append(Diagnostic(
        "warning", "control-derive-disagrees", f"observed.yaml/{key}",
        f"derive: evaluates to {row.derived_value} and the row ships "
        f"{row.authored_value}; the typed value still steers the geometry and "
        f"the disagreement is unsettled"))


def _check_seed(key: str, row: Observation, wide: WideCorpus,
                out: list[Diagnostic]) -> None:
    if row.kind != "seed" or not row.settles:
        return
    if wide.row(row.settles) is not None:
        out.append(Diagnostic(
            "info", "settled-seed-unresolved", f"observed.yaml/{key}",
            f"the probe {row.settles} this seed pre-registered now exists in "
            f"the bound artifact; run §1.5's ladder.  Report-only, "
            f"permanently -- a to-do marker, not a failure"))
