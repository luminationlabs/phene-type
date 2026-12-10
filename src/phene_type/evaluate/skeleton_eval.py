"""Tier 1 — the resolved skeleton against the population (EVALUATION-POPULATION §2.2).

The question, in the design's own words: *does the resolver, given the corpus
and a genome, place structural points where the population places them?*  The
answer is scored on the :class:`~phene_type.model.resolved.ResolvedGlyph` and
on nothing below it — this module imports no renderer, no rasteriser and no
contour, which is what makes a tier-1 result attributable to the description
language and the resolver rather than to the four stages after them (§0).

**What one row is.**  For each measure the adapter table binds
(:mod:`phene_type.evaluate.skeleton_adapters`), the skeleton's value is read
in the frame ``refdata/wide/domains.json`` states for that measure, and the
population's own row from ``refdata/wide/verdicts.json`` supplies ``n``,
``mean``, ``sd`` and the observed range.  Two numbers come back: the
**z-score** against the population, and, for a BANDED row, whether the value
falls in the **class band** — the observed range of the genome's own class,
derived from its two axes, because a BANDED quantity is a class value and not a
universal one
(§6.4, which is why ``evidence_check`` resolves a ``norm`` tag
through ``row["classes"][class]`` rather than through the whole-population
mean).

**"Inside", defined once.**  A measure lands inside when its value is within
the *observed range* of the population it is answerable to: ``[min, max]``
over the whole corpus for an INVARIANT row, ``[min, max]`` of the genome's
class for a BANDED one.  The range and not a multiple of sd, because that is
the statement the corpus actually makes — 72 real faces did this and none of
them did anything else — and because several INVARIANT rows have ``sd`` 0,
where every sd-based band is either empty or infinite.  The z-score is
reported beside it for the reader who wants the distance in the population's
own units, and is withheld where the row's ``sd`` is a rounding floor rather
than a spread (:data:`_DEGENERATE_SD`).

**The headline** is §2.2's: the share of INVARIANT and BANDED measures the
skeleton lands inside, with the outliers named.  It is a share of the
measures actually *read*: a measure whose glyph, edge or counter the corpus
does not have is reported as unread, never as a failure, and the count of
unread rows is printed next to the headline so the share can never be
improved by reading less.

**No score here is "the engine's"** (§2.4).  A tier-1 report is the
resolver's, over one corpus and one genome, and :func:`markdown` says so in
its title.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping

from phene_type.evaluate.skeleton_adapters import (
    View,
    adapters_by_measure,
    check_table,
    coverage,
)
from phene_type.resolver.resolve import ResolveResult

__all__ = [
    "MeasureScore",
    "OUTLIER_Z",
    "SkeletonReport",
    "evaluate",
    "markdown",
]

#: A read measure is called out as an outlier when it lands outside its band,
#: or when it is inside but this far from the population mean in sd.  The
#: second clause exists because an INVARIANT row's range can be wide while its
#: sd is tight (one face draws a P whose bowl does not close), and a value
#: sitting at the far edge of that range is a finding even though it is "in".
OUTLIER_Z = 2.0
#: Below this the population's ``sd`` is not a spread but a rounding floor.
#: A row 46 faces agree on to five decimal places (``g_loop_left_over_ink_width``
#: reads sd 3e-6) states a VALUE, and dividing a two-per-cent miss by it gives
#: a z of sixteen thousand -- arithmetic, not information.  Such rows report
#: no z-score; their band, which is the observed range, still binds.
_DEGENERATE_SD = 1e-5


@dataclass(frozen=True)
class MeasureScore:
    """One measure, read off the skeleton and set against its population row."""

    measure: str
    glyph: str
    verdict: str
    #: The skeleton's value, or ``None`` when the reading could not be taken.
    value: float | None
    #: Why not, when ``value`` is ``None`` — always a glyph, edge or counter
    #: the resolved set does not have.
    unread: str = ""
    n: int = 0
    mean: float | None = None
    sd: float | None = None
    #: The population's observed range, whole corpus.
    low: float | None = None
    high: float | None = None
    #: The band membership is judged against: the class's range for a BANDED
    #: row, the whole corpus's for an INVARIANT one.
    band: tuple[float, float] | None = None
    #: Which class supplied the band, empty for a whole-corpus band.
    band_class: str = ""
    z: float | None = None
    inside: bool | None = None
    #: The adapter's approximation, in words; empty where it makes none.
    note: str = ""

    @property
    def outlier(self) -> bool:
        if self.value is None:
            return False
        if self.inside is False:
            return True
        return self.z is not None and abs(self.z) >= OUTLIER_Z


@dataclass(frozen=True)
class SkeletonReport:
    """A tier-1 result: one resolver, one corpus, one genome."""

    genome: str
    style_class: str
    source: str
    scores: tuple[MeasureScore, ...]
    #: :func:`~phene_type.evaluate.skeleton_adapters.coverage`, per verdict.
    coverage: Mapping[str, Mapping[str, int]]
    notes: tuple[str, ...] = ()

    @property
    def read(self) -> tuple[MeasureScore, ...]:
        return tuple(s for s in self.scores if s.value is not None)

    @property
    def unread(self) -> tuple[MeasureScore, ...]:
        return tuple(s for s in self.scores if s.value is None)

    @property
    def inside(self) -> tuple[MeasureScore, ...]:
        return tuple(s for s in self.read if s.inside)

    @property
    def headline(self) -> float | None:
        """§2.2's headline: the share of read measures landing inside."""
        read = self.read
        return None if not read else len(self.inside) / len(read)

    def to_json(self) -> str:
        """The report as JSON, the way every other evaluate report writes
        itself: the rows verbatim, plus the derived counts, so a reader of
        the file gets the headline without recomputing it."""
        import json
        from dataclasses import asdict

        body = asdict(self)
        body["scores"] = [asdict(s) for s in self.scores]
        body["read"] = len(self.read)
        body["inside"] = len(self.inside)
        body["outliers"] = [s.measure for s in self.outliers]
        body["headline"] = self.headline
        return json.dumps(body, indent=2, sort_keys=True) + "\n"

    @property
    def outliers(self) -> tuple[MeasureScore, ...]:
        """The named ones, worst first; ties broken by name for determinism."""
        return tuple(sorted(
            (s for s in self.read if s.outlier),
            key=lambda s: (-(abs(s.z) if s.z is not None else math.inf),
                           s.measure)))


def _band(row: Mapping[str, object], style_class: str
          ) -> tuple[tuple[float, float] | None, str]:
    """The range a value is judged against, and which population supplied it.

    A BANDED row is a class value, so its band is the genome's own class row.
    A genome whose class the corpus never measured (or a caller that did not
    say which class) falls back to the whole-corpus range and the report says
    ``''`` for the class, so the fallback is visible rather than silent.
    """
    if str(row.get("verdict", "")) == "BANDED" and style_class:
        classes = row.get("classes")
        entry = classes.get(style_class) if isinstance(classes, dict) else None
        if isinstance(entry, dict):
            low, high = entry.get("min"), entry.get("max")
            if isinstance(low, (int, float)) and isinstance(high, (int, float)):
                return (float(low), float(high)), style_class
    low, high = row.get("min"), row.get("max")
    if isinstance(low, (int, float)) and isinstance(high, (int, float)):
        return (float(low), float(high)), ""
    return None, ""


def _score(adapter, view: View, row: Mapping[str, object], style_class: str
           ) -> MeasureScore:
    missing = [name for name in adapter.glyphs() if view.glyph(name) is None]
    verdict = str(row.get("verdict", ""))
    mean = row.get("mean")
    sd = row.get("sd")
    low, high = row.get("min"), row.get("max")
    band, band_class = _band(row, style_class)
    common = {
        "measure": adapter.measure, "glyph": adapter.glyph, "verdict": verdict,
        "n": int(row.get("n") or 0),
        "mean": float(mean) if isinstance(mean, (int, float)) else None,
        "sd": float(sd) if isinstance(sd, (int, float)) else None,
        "low": float(low) if isinstance(low, (int, float)) else None,
        "high": float(high) if isinstance(high, (int, float)) else None,
        "band": band, "band_class": band_class, "note": adapter.note,
    }
    if missing:
        return MeasureScore(value=None,
                            unread=f"not resolved: {', '.join(sorted(missing))}",
                            **common)
    # A sub-population row asks its question of a subset of the corpus, and a
    # genome outside that subset is outside the question — not a failure of
    # the reading and not a gap in the skeleton.  Said in the row's own terms
    # rather than as "no such counter", which would be true and misleading.
    if adapter.applies is not None and not adapter.applies(view):
        return MeasureScore(
            value=None,
            unread=f"outside the row's population: {adapter.population}",
            **common)
    reading = adapter.read(view)
    if reading is None or not math.isfinite(reading):
        return MeasureScore(
            value=None,
            unread="the skeleton has no such edge, node or counter", **common)
    # Coerced here and nowhere else: the readings come off numpy arrays, and a
    # report holding np.float64/np.bool_ compares equal but does not compare
    # `is True` and does not round-trip through JSON.
    value = float(reading)
    z = None
    if common["mean"] is not None and (common["sd"] or 0.0) > _DEGENERATE_SD:
        z = float((value - common["mean"]) / common["sd"])
    inside = None if band is None else bool(band[0] <= value <= band[1])
    return MeasureScore(value=value, z=z, inside=inside, **common)


def _short_source(source: object) -> str:
    """The population artifact named by its last three path parts.

    ``refdata/wide/verdicts.json`` in a checkout, the namespaced installed
    sibling in a wheel -- enough to say which population was read, and no
    machine path in a report that gets written to disk and shared.
    """
    from pathlib import Path

    text = str(source or "")
    return "/".join(Path(text).parts[-3:]) if text else ""


def evaluate(resolved: ResolveResult, wide, *, style_class: str = "",
             genome: str = "",
             reach: Mapping[str, tuple[float, float]] | None = None,
             renderer: str = "") -> SkeletonReport:
    """Score a resolved glyph set against the wide corpus (§2.2, tier 1).

    ``wide`` is the loaded verdicts artifact — a
    :class:`~phene_type.schema.evidence_check.WideCorpus`, as
    :func:`~phene_type.schema.evidence_check.load_wide` returns it.  The table
    is checked against it *first*: an adapter naming a measure the corpus does
    not have is a load error (§2.2), because a table that has drifted off the
    population is not measuring the population.

    ``style_class`` is the genome's own CLASS, derived from its two axes
    (:attr:`~phene_type.model.description.Genome.style_class`).  It is passed
    in rather than read off the result because :class:`ResolvedGlyph` carries
    no class — ARCHITECTURE §5 leaves the genome fully applied and its name
    behind — and it is what selects the class row a BANDED measure is judged
    against.  Omit it and every band widens to the whole corpus, which the
    report states in its notes.

    ``reach`` is, per glyph, the ``(left, right)`` ink the genome's renderer
    (named by ``renderer``, for the notes) draws past the body
    (:func:`phene_type.build.reach.reach_sides`); the ink box every row
    is read against is widened by it, which is the adapter table's fourth
    model.  None, the default, is the body itself: a renderer that draws
    nothing past it.  This module draws nothing; the caller supplies it.

    Typical use::

        from phene_type import api
        from phene_type.schema.evidence_check import load_wide

        corpus = api.load_corpus()
        genome = api.load_genome("neutral-grotesque")
        report = evaluate(api.resolve(corpus, genome), load_wide(),
                          style_class=genome.style_class, genome=genome.name)
        print(markdown(report))
    """
    check_table(wide)
    view = View(resolved.glyphs, reach)
    table = adapters_by_measure()
    scores = tuple(_score(table[measure], view, wide.row(measure), style_class)
                   for measure in sorted(table))
    notes: list[str] = []
    if not style_class:
        notes.append("no genome class given: every BANDED row is judged "
                     "against the whole corpus's range, not its class's")
    unread = [s for s in scores if s.value is None]
    if unread:
        notes.append(f"{len(unread)} adapted measure(s) unread on this corpus; "
                     f"they are listed and are not counted in the headline")
    if reach:
        notes.append(f"ink boxes widened by the ink renderer "
                     f"{renderer or '(unnamed)'} draws past the body, on "
                     f"{len(reach)} glyph(s)")
    notes.append("the skeleton carries no overshoot (ARCHITECTURE §7.3 makes "
                 "it the renderer's), so counter ceilings read low and floors "
                 "high by about one overshoot — see the adapter notes")
    return SkeletonReport(genome=genome, style_class=style_class,
                          source=_short_source(getattr(wide, "source", "")),
                          scores=scores,
                          coverage=coverage(wide), notes=tuple(notes))


# ---------------------------------------------------------------------------
# the sheet
# ---------------------------------------------------------------------------

def _num(value: float | None, places: int = 4) -> str:
    return "—" if value is None else f"{value:.{places}f}"


def markdown(report: SkeletonReport) -> str:
    """The human-readable tier-1 sheet.

    Titled for what it is: the resolver's score over one corpus and one
    genome.  §2.4 forbids printing any of this as "the engine's".
    """
    genome = report.genome or "(genome unnamed)"
    lines = [f"# Tier 1 — the resolver's skeleton against the population "
             f"({genome})", ""]
    lines.append(f"Population: `{report.source or 'refdata/wide/verdicts.json'}`"
                 f"; genome class: `{report.style_class or 'none given'}`.")
    lines.append("")

    headline = report.headline
    lines.append("## Headline")
    lines.append("")
    if headline is None:
        lines.append("No measure could be read on this corpus.")
    else:
        lines.append(
            f"**{len(report.inside)} of {len(report.read)} "
            f"({headline * 100:.1f} %)** INVARIANT and BANDED measures land "
            f"inside the population band; {len(report.unread)} unread.")
    lines.append("")

    lines.append("## Adapter coverage")
    lines.append("")
    lines.append("| verdict | adapted | out of scope | not yet | "
                 "unclassified | rows |")
    lines.append("|---|---|---|---|---|---|")
    for verdict in ("INVARIANT", "BANDED"):
        row = report.coverage.get(verdict)
        if row is None:
            continue
        lines.append(f"| {verdict} | {row['adapted']} | {row['out_of_scope']} "
                     f"| {row['not_yet']} | {row['unclassified']} | "
                     f"{row['total']} |")
    lines.append("")

    outliers = report.outliers
    lines.append("## Outliers")
    lines.append("")
    if not outliers:
        lines.append("None: every measure read lands inside its band and "
                     f"within {OUTLIER_Z:.0f} sd of the population mean.")
    else:
        lines.append("| measure | glyph | verdict | skeleton | population "
                     "mean ± sd | band | z | in |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for score in outliers:
            band = ("—" if score.band is None
                    else f"{score.band[0]:.3f}–{score.band[1]:.3f}")
            lines.append(
                f"| `{score.measure}` | {score.glyph} | {score.verdict} | "
                f"{_num(score.value)} | {_num(score.mean)} ± {_num(score.sd)} "
                f"| {band} | {_num(score.z, 2)} | "
                f"{'yes' if score.inside else 'NO'} |")
    lines.append("")

    lines.append("## Every measure")
    lines.append("")
    lines.append("| measure | glyph | verdict | skeleton | population "
                 "mean ± sd (n) | band | z | in |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for score in report.scores:
        if score.value is None:
            continue
        band = ("—" if score.band is None
                else f"{score.band[0]:.3f}–{score.band[1]:.3f}"
                     f"{' (' + score.band_class + ')' if score.band_class else ''}")
        lines.append(
            f"| `{score.measure}` | {score.glyph} | {score.verdict} | "
            f"{_num(score.value)} | {_num(score.mean)} ± {_num(score.sd)} "
            f"({score.n}) | {band} | {_num(score.z, 2)} | "
            f"{'yes' if score.inside else 'NO'} |")
    lines.append("")

    if report.unread:
        lines.append("## Unread")
        lines.append("")
        for score in report.unread:
            lines.append(f"- `{score.measure}` ({score.glyph}): {score.unread}")
        lines.append("")

    noted = [s for s in report.read if s.note]
    if noted:
        lines.append("## Approximations")
        lines.append("")
        for score in noted:
            lines.append(f"- `{score.measure}`: {score.note}")
        lines.append("")

    if report.notes:
        lines.append("## Notes")
        lines.append("")
        lines.extend(f"- {note}" for note in report.notes)
        lines.append("")
    return "\n".join(lines)
