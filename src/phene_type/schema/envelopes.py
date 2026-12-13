"""Tunable declarations, the genome's feature-name delta channel, and §13.1's
observed envelopes.

Three things live here, and nothing else:

1. :func:`declarations` — every ``tunable(<feature>, <neutral>)`` the corpus
   declares, with the glyph that declares it, its neutral, its units and its
   §2.9 evidence gate.  Declaration-side naming is the legal channel
   (§13.0.2's boundary paragraph): a *description* names its own
   features; a *genome* may not name a glyph.
2. :func:`envelope_of` — the §13.1 envelope a declaration implies.  A tunable
   needs no separate ``envelope:`` declaration: it cites a FREE row already,
   and that row's population ``[min, max]`` **is** the envelope.  A tunable
   admitted through the counted provisional door has no probe, hence no
   envelope, and §13.1 says so outright: *"Unprobed tunables have no envelope,
   so any genome override of one is beyond-observed by rule."*
3. :func:`check_tunables` — the genome-side check.  Per §14.3 the delta is
   checked **per declarer**: unmarked with any declarer landing outside its own
   envelope is an error naming the landers; ``beyond-observed(...)`` with every
   declarer inside is equally an error.  :func:`admissible_deltas` reads the
   same declarers and envelopes the other way round: the deltas the check
   passes, as the interval round a genome's own.

**This module is style-side bookkeeping and no resolver or renderer module may
import it** — that is F8's grep half made structural: the envelope has no path
into resolution, so it cannot bias, gate or default a rendering (§13.0.1).
The marker's *only* power is labeling; the value it wraps resolves through the
identical code path as an unmarked one.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from typing import Iterator, Mapping, Sequence

from phene_type.model.description import Corpus, Genome, Character, Alternate
from phene_type.model.errors import Diagnostic
from phene_type.model.placement_constructs import Tunable
from phene_type.schema.evidence_check import WideCorpus
from phene_type.schema.validate_constructs import walk_placements

__all__ = [
    "Carrier",
    "Declaration",
    "PROXY_UNCITABLE",
    "check_tunables",
    "declarations",
    "envelope_of",
    "generic_name_findings",
    "landings",
    "registry_carriers",
    "registry_envelope_findings",
    "through_derive",
    "unobserved_envelopes",
]

#: A tunable name may not be a letter name or a codepoint (§14.3's linter
#: rule): the name is what makes the parameter feature-generic, so an
#: identity-shaped one re-opens the door §13.0.2 closes.
_CODEPOINT = re.compile(r"^(0x[0-9a-fA-F]+|u\+?[0-9a-fA-F]{4,6}|uni[0-9a-fA-F]{4,6})$",
                        re.IGNORECASE)


@dataclass(frozen=True)
class Declaration:
    """One ``tunable(<feature>, <neutral>)`` as the corpus declares it."""

    feature: str
    neutral: float
    glyph: str
    alternate: str
    where: str
    #: ``degrees`` for an ``angle:`` tunable, ``frac`` for a placement.
    units: str = "frac"
    evidence: tuple[object, ...] = ()
    #: The ``derive:`` of the ledger row this declaration's neutral
    #: came from, when that row is a CONTROL whose expression takes a domain
    #: step over its single population row.  Empty otherwise -- which is every
    #: ordinary declaration, whose neutral IS its row's own number.  The
    #: envelope is pushed through it (:func:`envelope_of`), so a control that
    #: turns a width ratio into a body fraction is judged in the domain it
    #: actually lands in instead of reading unprobed.
    derive: str = ""
    #: A CLASS-INDEXED dial (a ``measured: ... by: class`` binding carrying
    #: ``correction: genome``): the norm row's columns and key.  Its neutral
    #: is the genome's own class column and its envelope that class's own
    #: population range, both read per genome in :func:`landings`.
    columns: Mapping[str, float] | None = None
    norm_measure: str = ""

    @property
    def measure(self) -> str | None:
        """The FREE row this declaration cites, if it is probed at all."""
        if self.norm_measure:
            return self.norm_measure
        for tag in self.evidence:
            if getattr(tag, "kind", None) == "free":
                return getattr(tag, "measure", None)
        return None

    @property
    def probed(self) -> bool:
        return self.measure is not None


def _tunables_of(alternate: Alternate) -> Iterator[tuple[str, Tunable, str]]:
    """Every tunable a alternate declares — placements, ``angle:``, ``camber:``
    and an aperture counter's ``neutral:``.

    Every site is here for the same reason: a declaration is a declaration
    wherever it is written,
    and F6's census, the envelope check and the identity-keyed-name linter must
    see all of them or they are censuses of a subset.
    """
    for where, value in walk_placements(alternate):
        if value.kind == "tunable" and isinstance(value.form, Tunable):
            yield where, value.form, "frac"
    for edge_id, edge in sorted(alternate.edges.items()):
        if edge.angle is not None and edge.angle.tunable is not None:
            yield f"edges/{edge_id}/angle", edge.angle.tunable, "degrees"
        if edge.camber is not None and edge.camber.tunable is not None:
            yield f"edges/{edge_id}/camber", edge.camber.tunable, "frac"
        if edge.taper is not None and edge.taper.tunable is not None:
            # `taper:`'s ratio is a declared DOF exactly as `camber:`'s is.
            # Without this line a genome could not address `bar_taper` at all
            # (`tunable-undeclared`), and the §13.1 envelope gate would never
            # check where a house put it.
            yield f"edges/{edge_id}/taper", edge.taper.tunable, "frac"
    for counter_id, counter in sorted(alternate.counters.items()):
        if isinstance(counter.neutral, Tunable):
            yield f"counters/{counter_id}/neutral", counter.neutral, "frac"
    for node_id, spec in sorted(alternate.terminals.items()):
        finish = spec.finish
        if finish is not None and isinstance(finish.swell_tunable, Tunable):
            # a terminal's swell is a declared DOF exactly as a taper's ratio
            yield f"terminals/{node_id}/finish/swell", finish.swell_tunable, "frac"


def declarations(corpus: Corpus) -> tuple[Declaration, ...]:
    """Every tunable the corpus declares, over every letter and alternate.

    Scope is **all alternates**, matching F6's census (§2.0 item 16): a feature
    declared only by a non-default alternate is still a declaration, and a
    genome that selects that alternate must see the same envelope check.
    """
    ledger = getattr(corpus, "observations", None)
    out: list[Declaration] = []
    for name, letter in sorted(corpus.characters.items()):
        for alternate_name, alternate in sorted(letter.alternates.items()):
            for where, form, units in _tunables_of(alternate):
                if any(where.startswith(path) for path in alternate.generated):
                    # §8.0's counting rule (ledger 19): a generated element
                    # restates its source's declaration -- A's mirrored bar is
                    # the SAME tunable, not a second one.  Counting it twice
                    # would name one glyph twice in every envelope message.
                    continue
                out.append(Declaration(
                    feature=form.name, neutral=float(form.default),
                    glyph=name, alternate=alternate_name,
                    where=f"{name}/{alternate_name}/{where}",
                    units=units, evidence=tuple(form.evidence),
                    derive=_row_derive(ledger, form)))
            for where, value in walk_placements(alternate):
                # a class-indexed placement a genome may hold off its column
                dial = getattr(value.form, "dial", None)
                if value.kind != "norm" or dial is None:
                    continue
                if any(where.startswith(path) for path in alternate.generated):
                    continue
                out.append(Declaration(
                    feature=dial, neutral=math.nan, glyph=name,
                    alternate=alternate_name,
                    where=f"{name}/{alternate_name}/{where}",
                    columns=dict(value.form.columns),
                    norm_measure=value.form.key))
            for node_id, spec in sorted(alternate.terminals.items()):
                # a class-indexed swell a genome may hold off its column
                swell = getattr(spec.finish, "swell_tunable", None)
                dial = getattr(swell, "dial", None)
                if dial is None:
                    continue
                where = f"terminals/{node_id}/finish/swell"
                if any(where.startswith(path) for path in alternate.generated):
                    continue
                out.append(Declaration(
                    feature=dial, neutral=math.nan, glyph=name,
                    alternate=alternate_name,
                    where=f"{name}/{alternate_name}/{where}",
                    columns=dict(swell.columns), norm_measure=swell.key))
    return tuple(out)


def for_class(declaration: Declaration, style_class: str) -> Declaration:
    """A class-indexed declaration with its neutral read for one class.

    Every other declaration comes back unchanged.  A class with no column is
    the resolver's error to name, so it is left with no neutral here."""
    if declaration.columns is None:
        return declaration
    column = declaration.columns.get(style_class)
    return replace(declaration,
                   neutral=math.nan if column is None else float(column))


def _row_derive(ledger, form: Tunable) -> str:
    """The ``derive:`` of the ledger row *form*'s neutral was joined from.

    Empty unless that row is a ``control`` carrying one -- which is how a
    CORRECTED CONTROL states the population's own number for a quantity the
    population measures in another domain.

    **The test is whether the expression MOVES the row's number.**  A
    corrected control states the population's number in another domain: the
    claim names the POPULATION row inside the derive
    (``placement._derived_measure``) while the ledger key is the control's,
    and the row's raw ``[min, max]`` was never that declaration's envelope.  A
    row-read neutral usually carries the identity, ``derive: row(<its own
    key>)`` -- the row's number IS the neutral, so pushing the expression
    through a second time would state a range the row never had, and this
    returns nothing for it.

    **The predicate is the identity test, not a key comparison.**  "Does the
    claim name a different key" is the identity case *most* of the time and
    is not the same question.  Three self-keyed neutrals carry ``derive:
    -row(<its own key>)`` -- a times-of-descender multiplier stated positive
    against a row signed downward (g's, j's and y's tails) -- so the
    neutral is ``+0.322`` while the row's band is ``[-0.636, -0.08]``, and
    §13.1 read EVERY delta on those dials, including ``+0.001``, as an
    excursion.  Two shipped genomes carry that gap as a written-out override
    and say so.  The honest test is whether the expression is the identity on
    the row, and a negation is not.
    """
    origin = getattr(form, "origin", None)
    key = getattr(origin, "key", None)
    row = None if (ledger is None or not key) else ledger.get(key)
    text = getattr(row, "derive", None) or ""
    if not text:
        return ""
    for tag in form.evidence:
        if getattr(tag, "kind", None) == "free":
            measure = getattr(tag, "measure", None)
            if not measure:
                return ""
            if measure != key:
                return text            # a corrected control's domain step
            return "" if _is_identity(text) else text
    return ""


def _is_identity(derive: str) -> bool:
    """Whether *derive* leaves its single ``row(...)`` reading unchanged.

    Two probes, not one: ``-row(x)`` fixes 0.0 and ``row(x) * 0`` fixes
    nothing else, so a single probe can answer either question wrongly.  A
    expression this walk cannot evaluate is treated as the identity, which is
    the conservative answer -- it states no
    envelope the row did not already have.
    """
    for probe in (1.0, 2.0):
        got = through_derive(derive, probe)
        if got is None:
            return True
        if abs(got - probe) > 1e-12:
            return False
    return True


def through_derive(derive: str, value: float) -> float | None:
    """*derive* evaluated with its single ``row(...)`` read as *value*.

    The expression is the one :func:`~phene_type.model.placement.
    _derived_measure` already checked is arithmetic over exactly one
    population row, so pushing a number through it is the same walk without
    the artifact: it turns a reading OF THE ROW into a reading in the
    declaration's own domain.  ``None`` where the expression holds anything
    this walk does not map, which is the honest "no answer" the callers fall
    back from.
    """
    from phene_type.model.expr import (
        Binary, Call, Number, Unary, parse_arith)

    try:
        node = parse_arith(derive, where="derive")
    except Exception:                                         # noqa: BLE001
        return None

    def ev(item) -> float:
        if isinstance(item, Number):
            return float(item.value)
        if isinstance(item, Unary):
            return -ev(item.operand)
        if isinstance(item, Binary):
            left, right = ev(item.left), ev(item.right)
            if item.op == "+":
                return left + right
            if item.op == "-":
                return left - right
            if item.op == "*":
                return left * right
            if right == 0:
                raise ZeroDivisionError
            return left / right
        if isinstance(item, Call) and item.head == "row":
            return float(value)
        if isinstance(item, Call) and item.head == "kappa" \
                and len(item.positional) == 1:
            from phene_type.resolver.curves import kappa   # noqa: PLC0415
            return kappa(ev(item.positional[0]))
        raise TypeError(item)

    try:
        return ev(node)
    except Exception:                                         # noqa: BLE001
        return None


def envelope_of(declaration: Declaration, wide: WideCorpus,
                style_class: str | None = None) -> tuple[float, float] | None:
    """§13.1's *implied* envelope: the cited FREE row's population range.

    ``None`` means "no envelope" — an unprobed tunable, admitted through §2.9's
    counted provisional door.  That is honest and counted (F6's
    ``unprobed-tunable`` column), not a silent pass.

    **The band is pushed through a derived control's ``derive:``.**  Where
    the declaration's neutral came from a control row that states the
    population's number in ANOTHER DOMAIN -- ``quotedblright_near_control`` is
    ``0.318 / row(quotedblright_over_single_width_ratio)``, a width ratio read
    as a body fraction -- the row's raw ``[min, max]`` is not this
    declaration's envelope and never was.  Evaluating the expression at each
    end gives the envelope in the domain the dial lands in, and the ends may
    SWAP (they do for every reciprocal), so the pair is re-ordered.  Without
    this, the four rows that close those domain steps read unprobed and every
    delta on them is an unmarked excursion.
    """
    measure = declaration.measure
    if measure is None:
        return None
    row = wide.rows.get(measure)
    if row is None:
        return None
    if declaration.columns is not None and style_class is not None:
        # a class-indexed dial is judged against its own class's range: the
        # pooled range is exactly what a BANDED row says is not one band.
        # With no class in hand (a census over the corpus alone) the row's
        # own range is what there is to state
        classes = row.get("classes")
        row = classes.get(style_class) if isinstance(classes, dict) else None
        if not isinstance(row, dict):
            return None
    low, high = row.get("min"), row.get("max")
    if not isinstance(low, (int, float)) or not isinstance(high, (int, float)):
        return None
    low, high = float(low), float(high)
    if declaration.derive:
        ends = (through_derive(declaration.derive, low),
                through_derive(declaration.derive, high))
        if None in ends:
            return None
        low, high = min(ends), max(ends)          # a reciprocal swaps them
    return (low, high)


def landings(corpus: Corpus, genome: Genome, wide: WideCorpus
             ) -> Mapping[str, tuple[tuple[Declaration, float,
                                           tuple[float, float] | None], ...]]:
    """Per set feature: where each declarer lands, and in what envelope.

    The delta is a signed offset from **each declaration's own neutral**
    (§14.3), so one dial can move differently-seeded features together while
    each keeps its own evidence — which is why the envelope is checked per
    declarer and never once for the name.
    """
    by_feature: dict[str, list[Declaration]] = {}
    for declaration in declarations(corpus):
        by_feature.setdefault(declaration.feature, []).append(declaration)
    out: dict[str, tuple] = {}
    for feature, setting in sorted(genome.tunables.items()):
        klass = genome.style_class
        rows = tuple(
            (declaration, declaration.neutral + setting.delta,
             envelope_of(declaration, wide, klass))
            for declaration in (for_class(d, klass)
                                for d in by_feature.get(feature, ())))
        out[feature] = rows
    return out


def generic_name_findings(corpus: Corpus) -> tuple[Diagnostic, ...]:
    """§14.3's linter rule: a tunable name may not be a letter or a codepoint.

    The name is the whole mechanism by which a single-glyph parameter stays
    *feature*-keyed — "any future glyph bearing the same feature would
    participate" (§13.0.2).  ``tunable(B, 0.50)`` would be the identity key
    under another spelling, so it is refused at declaration time.
    """
    letters = {name.lower() for name in corpus.characters}
    out: list[Diagnostic] = []
    for declaration in declarations(corpus):
        name = declaration.feature
        lowered = name.lower()
        if lowered in letters or (len(name) == 1 and name.isalnum()) \
                or _CODEPOINT.match(name):
            out.append(Diagnostic(
                "error", "tunable-identity-keyed", declaration.where,
                f"tunable({name}, ...) is named for a glyph, not a feature; "
                f"§14.3 requires a feature-generic name so that any future "
                f"glyph bearing the same feature participates in the same "
                f"genome dial (§13.0.2)"))
    return tuple(out)


def check_tunables(corpus: Corpus, genome: Genome, wide: WideCorpus | None
                   ) -> tuple[Diagnostic, ...]:
    """The §14.3 genome-side check: unknown names, and §13.1's marker truth."""
    out: list[Diagnostic] = []
    declared = declarations(corpus)
    known = {declaration.feature for declaration in declared}
    for feature, setting in sorted(genome.tunables.items()):
        at = f"{genome.name}/tunables/{feature}"
        if feature not in known:
            out.append(Diagnostic(
                "error", "tunable-undeclared", at,
                f"no corpus glyph declares tunable({feature}, ...); a genome "
                f"addresses a FEATURE the description declares and can invent "
                f"none of its own (§14.3).  Declared features: "
                f"{sorted(known)}"))
    if wide is None:
        if genome.tunables:
            out.append(Diagnostic(
                "warning", "envelope-unchecked", f"{genome.name}/tunables",
                "the wide-corpus artifact is unavailable, so §13.1's envelope "
                "dimension is skipped -- never silently passed"))
        return tuple(out)

    for feature, rows in landings(corpus, genome, wide).items():
        setting = genome.tunables[feature]
        at = f"{genome.name}/tunables/{feature}"
        if not rows:
            continue                       # already reported as undeclared
        outside: list[str] = []
        unprobed: list[str] = []
        for declaration, landing, envelope in rows:
            if envelope is None:
                unprobed.append(f"{declaration.glyph} (unprobed)")
                continue
            low, high = envelope
            if landing < low - 1e-9 or landing > high + 1e-9:
                outside.append(
                    f"{declaration.glyph} {landing:.4g} outside "
                    f"[{low:.4g}, {high:.4g}] ({declaration.measure})")
        beyond = outside + unprobed
        if beyond and not setting.beyond_observed:
            out.append(Diagnostic(
                "error", "tunable-unmarked-beyond-observed", at,
                f"{setting.delta:+g} lands outside the observed envelope for: "
                f"{'; '.join(beyond)}.  An excursion is legal and first-class, "
                f"never silent: write it "
                f"'beyond-observed({setting.delta:+g})' (§13.1).  The marker "
                f"labels; it does not gate."))
        if not beyond and setting.beyond_observed:
            out.append(Diagnostic(
                "error", "tunable-marked-in-envelope", at,
                f"{setting.source} is marked beyond-observed, but every "
                f"declarer lands inside its own envelope "
                f"({'; '.join(f'{d.glyph} {l:.4g} in [{e[0]:.4g}, {e[1]:.4g}]' for d, l, e in rows if e)}); "
                f"§13.1 refuses a marked in-envelope value -- no crying wolf"))
    return tuple(out)


@dataclass(frozen=True)
class Admissible:
    """The deltas one tunable may take before :func:`check_tunables` refuses
    it, as the interval round the genome's own delta.

    ``low`` and ``high`` are ``None`` where that side is unbounded.  A bound
    is *closed* (the delta may sit on it) for an unmarked tunable, which
    must land inside every declarer's envelope, and *open* (the delta must
    stay strictly past it) for a ``beyond-observed`` one, which must land
    outside at least one.
    """

    low: float | None
    high: float | None
    closed: bool


def admissible_deltas(corpus: Corpus, genome: Genome, wide: WideCorpus
                      ) -> Mapping[str, Admissible | None]:
    """Per tunable ``genome`` sets: where its delta may move, its marker
    kept, with :func:`check_tunables` still passing it.

    Read from the same declarers and envelopes the check reads
    (:func:`landings`, :func:`envelope_of`): each declarer accepts the deltas
    that land it inside its own envelope, ``[low - neutral, high -
    neutral]``, and an unprobed declarer accepts none.  An unmarked delta
    must satisfy every declarer, so its interval is their intersection; a
    ``beyond-observed`` delta must leave at least one, so its interval is the
    side of that intersection the genome's own delta stands on; ``None``
    for a feature whose own delta is itself refused (the check reports it).
    """
    return {feature: _admissible(genome.tunables[feature], rows)
            for feature, rows in landings(corpus, genome, wide).items()}


def _admissible(setting, rows) -> Admissible | None:
    if not rows:
        return None
    if any(envelope is None for _d, _l, envelope in rows):
        low = high = None                  # no delta lands every declarer in
    else:
        low = max(envelope[0] - d.neutral for d, _l, envelope in rows)
        high = min(envelope[1] - d.neutral for d, _l, envelope in rows)
        if low > high + 1e-9:
            low = high = None
    delta = setting.delta
    if not setting.beyond_observed:
        if low is None or not low - 1e-9 <= delta <= high + 1e-9:
            return None
        return Admissible(low, high, closed=True)
    if low is None:
        return Admissible(None, None, closed=False)
    if delta < low - 1e-9:
        return Admissible(None, low, closed=False)
    if delta > high + 1e-9:
        return Admissible(high, None, closed=False)
    return None


def beyond_observed_count(corpus: Corpus, genome: Genome,
                          wide: WideCorpus | None) -> int:
    """F6's per-genome ``beyond-observed`` column — reported, never gated.

    An excursion is a fact about a genome, not a debt of the corpus, so this
    number is printed and never compared against a baseline (§13.1, F6).
    """
    if wide is None:
        return 0
    total = 0
    for _feature, rows in landings(corpus, genome, wide).items():
        for declaration, landing, envelope in rows:
            if envelope is None:
                total += 1
                continue
            low, high = envelope
            if landing < low - 1e-9 or landing > high + 1e-9:
                total += 1
    return total


# ---------------------------------------------------------------------------
# §13.1's registry and classtable envelope declarations
# ---------------------------------------------------------------------------
#
# Scope, from §13.1: envelopes attach to the STYLE CARRIERS -- registry role
# parameters, classtable entries and tunables -- the quantities genomes set.
# Tunables need no declaration: theirs is *implied* by the cited FREE row, and
# :func:`envelope_of` above is where that is read.  What lands here is the
# other two.
#
# The declaration is a CACHE WITH PROVENANCE, not a second source of truth:
# `observed:` and `classes:` are the bound row's own numbers, written where a
# reader of params.yaml can see them, and re-derived from the row by the check
# below.  A drifting cache is a finding, which is what stops the readability
# from costing a Rule Zero violation.

#: A proxy binding is the closest published CORRELATE, not
#: the quantity.  It may never be cited as ``evidence:`` anywhere -- you cannot
#: hard-gate a claim on a quantity the probe does not actually measure -- and
#: the prose renders it "indicatively between ... (proxy measure -- not
#: citable)".
PROXY_UNCITABLE = True


@dataclass(frozen=True)
class Carrier:
    """One enveloped style carrier: where it is declared and what it declares."""

    kind: str                        # "role param" | "position" | "classtable"
    name: str                        # "shoulder.spring", "classtables.crown_step"
    where: str
    envelope: object                 # description.Envelope


def _carrier_kind(name: str) -> str:
    head = name.split(".", 1)[0]
    if head == "classtables":
        return "classtable"
    return "position" if head == "positions" else "role param"


def registry_carriers(corpus: Corpus) -> tuple[Carrier, ...]:
    """Every envelope declared for a registry carrier, in a stable order.

    The declarations are ``observations/envelopes.yaml``'s, keyed by
    carrier; the carrier's EXISTENCE is still the registry's, so an envelope
    for a name the registry does not declare is not a carrier -- it is the
    ``envelope-unknown-carrier`` finding below.
    """
    registry = corpus.registry
    out: list[Carrier] = []
    for name, envelope in sorted(getattr(corpus, "envelopes", {}).items()):
        if not _declared(registry, name):
            continue
        out.append(Carrier(kind=_carrier_kind(name), name=name,
                           where=f"envelopes.yaml/{name}", envelope=envelope))
    return tuple(out)


def _declared(registry, name: str) -> bool:
    head, _, leaf = name.partition(".")
    if head == "classtables":
        return leaf in getattr(registry, "classtables", {})
    return bool(getattr(registry, "has", None)) and registry.has(head, leaf)


def carrier_ranges(carrier: Carrier, wide: "WideCorpus | None"
                   ) -> tuple[tuple[float, float] | None,
                              dict[str, tuple[float, float]]]:
    """``(observed, classes)`` for one carrier, READ FROM THE ARTIFACT.

    There is no cached copy of the two beside the declaration: a range
    computed from the row at the point of use cannot drift from it, so there
    is no drift to check for and no copy of the row's numbers in the corpus.

    **The binding's ``as:`` is applied here**, which is the whole of what it
    is for.  Where the row measures the carrier's COMPLEMENT -- the relief
    against the ink that survives, the back-lean against the tangent's own
    signed direction -- the row's raw ``[min, max]`` is a range in the row's
    units and not in the dial's, and reporting it as the dial's band states a
    number no dial ever takes.  The conversion is arithmetic over the bound
    row (the loader checks that), so the band is the two ends pushed through
    it; a decreasing conversion swaps them, exactly as
    :func:`envelope_of` already handles for a control's ``derive:``.
    """
    if wide is None or carrier.envelope.unobserved:
        return None, {}
    row = wide.rows.get(carrier.envelope.measure or "")
    if row is None:
        return None, {}
    convert = getattr(carrier.envelope, "as_", "")
    classes: dict[str, tuple[float, float]] = {}
    entries = row.get("classes")
    if isinstance(entries, dict):
        for style_class, entry in entries.items():
            span = _row_range(entry) if isinstance(entry, dict) else None
            span = _converted(span, convert)
            if span is not None:
                classes[str(style_class)] = span
    return _converted(_row_range(row), convert), classes


def _converted(span: tuple[float, float] | None, convert: str
               ) -> tuple[float, float] | None:
    """*span* in the carrier's own units, through the binding's ``as:``."""
    if span is None or not convert:
        return span
    ends = (through_derive(convert, span[0]), through_derive(convert, span[1]))
    if None in ends:
        return None
    return (min(ends), max(ends))               # a complement swaps them


def unobserved_envelopes(corpus: Corpus) -> tuple[str, ...]:
    """F6's ``unobserved-envelope`` column: the carriers with no observation.

    *Legal, honest, and counted* (§13.1).  It exposes which style knobs are
    observation-grounded and which are constructor-fitted, and each entry names
    the one measurement that would close it, so the column reads as a work list
    rather than as a shrug.  **It must not grow.**
    """
    return tuple(carrier.name for carrier in registry_carriers(corpus)
                 if carrier.envelope.unobserved)


def _row_range(row) -> tuple[float, float] | None:
    low, high = row.get("min"), row.get("max")
    if isinstance(low, (int, float)) and isinstance(high, (int, float)):
        return (float(low), float(high))
    return None


def registry_envelope_findings(corpus: Corpus, wide: WideCorpus | None
                               ) -> tuple[Diagnostic, ...]:
    """F5, applied to the envelope declarations: re-derive, and fail on drift.

    §13.1: the declaration is *"a readable, provenance-carrying cache, not a
    second source of truth"*.  The dimensions:

    ``envelope-unknown-carrier``
        the table envelopes a name ``corpus/params.yaml`` does not declare.
        The carrier table and the registry are separate files, so a carrier
        that is renamed or retired leaves a declaration addressing nobody --
        the same shape as a ``claims:`` entry whose site is gone.
    ``envelope-unknown-measure``
        the row does not exist in the bound artifact.  Same shape as an
        evidence citation naming no row, for the same reason.

    There is no range-drift dimension: :func:`carrier_ranges` computes the
    range from the row at the point of use, so the declaration IS the row --
    zero by construction rather than zero by a check.

    ``envelope-unobserved-without-a-probe``
        an unobserved envelope that names no measurement which would close it.
        The column is a work list; an entry with no wish is a shrug wearing
        the column's clothes.
    ``envelope-proxy-cited``
        a carrier whose envelope is a PROXY also using that measure as its own
        ``evidence:``.  §4.3: a proxy binding is indicative and can never be a
        warrant *for the carrier it is a proxy for*.

        The rule is scoped to the carrier deliberately.  Read as "a proxy
        binding can never be cited as ``evidence:`` **anywhere**" it would
        make e's ``throat_gap`` illegal, because it cites
        ``e_aperture_over_x_height`` -- a proxy for ``aperture.openness``
        (openness is a MULTIPLIER given an ABSOLUTE envelope) but the exact
        quantity of e's throat, FREE.  What makes a binding a proxy is the
        relation between THAT CARRIER and the row, so that is what the rule
        binds.
    """
    out: list[Diagnostic] = []
    carriers = registry_carriers(corpus)
    for name in sorted(getattr(corpus, "envelopes", {})):
        if _declared(corpus.registry, name):
            continue
        out.append(Diagnostic(
            "error", "envelope-unknown-carrier", f"envelopes.yaml/{name}",
            f"{name} names no entry of corpus/params.yaml; an envelope says "
            f"where a declared carrier has been observed, and a declaration "
            f"addressing nobody observes nothing"))
    if wide is None:
        if carriers:
            out.append(Diagnostic(
                "warning", "envelope-unchecked", "envelopes.yaml",
                "the wide-corpus artifact is unavailable, so §13.1's envelope "
                "declarations are not resolved -- never silently passed"))
        return tuple(out)

    proxies: dict[str, str] = {}
    for carrier in carriers:
        envelope = carrier.envelope
        if envelope.unobserved:
            if not envelope.wants:
                out.append(Diagnostic(
                    "warning", "envelope-unobserved-without-a-probe",
                    carrier.where,
                    f"{carrier.name} declares no observation and names no "
                    f"measurement that would give it one; F6's column is a "
                    f"work list"))
            continue
        measure = envelope.measure or ""
        row = wide.rows.get(measure)
        if row is None:
            out.append(Diagnostic(
                "error", "envelope-unknown-measure", carrier.where,
                f"{measure} names no row of the bound artifact; an envelope is "
                f"derived from a measurement or it says 'unobserved' (§13.1)"))
            continue
        if envelope.proxy:
            proxies[measure] = carrier.name
        observed, _classes = carrier_ranges(carrier, wide)
        if observed is None:
            out.append(Diagnostic(
                "error", "envelope-unreadable-range", carrier.where,
                f"{measure} exists but states no [min, max]; an envelope that "
                f"resolves to no range is a declaration nothing can judge a "
                f"`beyond-observed()` against (§13.1)"))

    for carrier in carriers:
        envelope = carrier.envelope
        if not envelope.proxy:
            continue
        entry = _registry_entry(corpus, carrier)
        for tag in getattr(entry, "evidence", ()):
            if getattr(tag, "measure", None) == envelope.measure:
                out.append(Diagnostic(
                    "error", "envelope-proxy-cited", carrier.where,
                    f"{carrier.name} binds {envelope.measure} as a PROXY -- the "
                    f"closest published correlate, not the quantity -- and then "
                    f"cites it as its own warrant; a proxy is indicative and "
                    f"can never be the evidence for the carrier it stands in "
                    f"for"))
    assert proxies is not None
    return tuple(out)


def _registry_entry(corpus: Corpus, carrier: Carrier):
    head, _, name = carrier.name.partition(".")
    if carrier.kind == "classtable":
        return corpus.registry.classtables.get(name)
    return corpus.registry.params.get(head, {}).get(name)


# ---------------------------------------------------------------------------
# the inside corner radius a genome states
# ---------------------------------------------------------------------------

#: The renderer key a genome states its inside corner radius under, in stems
#: (``renderer_params.<renderer>.fillet``; ``render/grotesque.py``).
INSIDE_CORNER_KEY = "fillet"
#: The population rows the radius's range is read from: the square tees
#: (``tools/measure_crotch_radius.py``), each a face's radius over its stem.
INSIDE_CORNER_ROWS = ("H_bar_corner_radius_over_cap_stem",
                      "E_arm_corner_radius_over_cap_stem",
                      "F_arm_corner_radius_over_cap_stem",
                      "T_crotch_corner_radius_over_cap_stem",
                      "t_bar_corner_radius_over_lc_stem",
                      "f_bar_corner_radius_over_lc_stem")


def inside_corner_range(wide: WideCorpus | None
                        ) -> tuple[float, float] | None:
    """The population's range of the inside corner radius, in stems: from 0
    to the median, over the six square-tee rows, of each row's population
    maximum.  A face's own radius over its square tees (the median of its
    readings) is never above it, since each reading is at most its site's
    maximum, and the roundest face reads exactly it (0.247, 2026-12-11).
    ``None`` where the rows are not installed."""
    if wide is None:
        return None
    maxima = sorted(float(wide.rows[m]["max"]) for m in INSIDE_CORNER_ROWS
                    if m in wide.rows)
    if len(maxima) != len(INSIDE_CORNER_ROWS):
        return None
    middle = len(maxima) // 2
    top = (maxima[middle] if len(maxima) % 2
           else 0.5 * (maxima[middle - 1] + maxima[middle]))
    return 0.0, top


def check_inside_corner(genome: Genome, wide: WideCorpus | None
                        ) -> tuple[Diagnostic, ...]:
    """A stated inside corner radius lies within the population's range
    (decision 2026-12-13): a genome that states one in any renderer's block
    states a number from 0 to :func:`inside_corner_range`'s top."""
    out: list[Diagnostic] = []
    stated = [(renderer, block[INSIDE_CORNER_KEY])
              for renderer, block in sorted(genome.renderer_params.items())
              if isinstance(block, Mapping) and INSIDE_CORNER_KEY in block]
    if not stated:
        return ()
    span = inside_corner_range(wide)
    for renderer, value in stated:
        at = f"{genome.name}/renderer_params/{renderer}/{INSIDE_CORNER_KEY}"
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value):
            out.append(Diagnostic(
                "error", "inside-corner-not-a-number", at,
                f"the inside corner radius is a number of stems, not "
                f"{value!r}"))
            continue
        if span is None:
            out.append(Diagnostic(
                "warning", "envelope-unchecked", at,
                "the wide-corpus artifact is unavailable, so the inside "
                "corner radius's range is skipped -- never silently passed"))
            continue
        low, high = span
        if not low - 1e-9 <= float(value) <= high + 1e-9:
            out.append(Diagnostic(
                "error", "inside-corner-outside-population", at,
                f"an inside corner radius of {float(value):g} stems lies "
                f"outside the population's {low:g} to {high:.4g} (the median "
                f"of the square-tee rows' maxima: "
                f"{', '.join(INSIDE_CORNER_ROWS)})"))
    return tuple(out)
