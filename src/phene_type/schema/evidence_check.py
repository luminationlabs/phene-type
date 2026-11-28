"""The evidence checker: F5, all five dimensions (§6.2).

A checker that resolves a measure name and compares its *verdict string*
validates nothing: it cannot see a corpus asserting a value at the 99th
percentile of the measured range, it cannot see P citing a row that measures
B, and it cannot see a width ratio citing a right-reach measurement.  So the
tag binds measure -> (value, tolerance, domain, subject) and this module
re-checks all four, plus existence:

1. **existence** -- the measure names a row of ``refdata/wide/verdicts.json``.
   A citation of a row that does not exist -- P or R citing a ``P_*`` row --
   is an error, not a silent pass: the claim is illegal until a probe
   measures it, and until then the honest tag is ``provisional("...")``.
2. **verdict** -- ``invariant`` requires INVARIANT, ``norm`` BANDED, ``free``
   FREE.
3. **value** -- ``|value - mean| <= tol`` against the row's own mean and
   tolerance (``norm``: the named class's mean).  So B's ``widest-at 0.30``
   passes today (0.019 <= 0.03) and fails the day a grown corpus moves the
   mean, which is the intended behaviour.
4. **domain** -- the claimed domain must equal the measure's own, resolved
   through ``refdata/wide/domains.json``.  Where domains legitimately coincide
   for one glyph (B's bowls share ink-left, so right-reach IS width), the
   coincidence is *declared* with ``note:`` and accepted; undeclared, it is an
   error.  Without ``domains.json`` the dimension reports one warning and is
   skipped -- never silently passed.
5. **subject** -- the measure's subject glyph (its ``<glyph>_`` prefix,
   case-sensitive) must be the asserting glyph.  A cross-subject claim is a
   legitimate *hypothesis* and must be spelled ``provisional("...")``.

The reverse direction (:func:`unclaimed_invariants`) is report-only: INVARIANT
rows that no corpus file asserts.  It counts a **composition** as an
assertion (:func:`composition_claims`):
BOUNDARIES §2.1 puts the identity claim in "the relation's existence in the
description", so colon's two ``use: period/dot`` blocks already say *colon's
dots are period's dot* -- restating that in an ``asserts:`` tag would file the
same claim twice and make the report demand ceremony rather than evidence.
The forward direction (:func:`check_evidence`) is unaffected: a composition
is structure, and structure is not asked to carry a value.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Mapping, Sequence

from phene_type.model.constructs import Landmark
from phene_type.model.description import Corpus, Character, Alternate
from phene_type.model.errors import Diagnostic, SchemaError
from phene_type.model.evidence import Evidence
from phene_type.schema.loader import refdata_root as _refdata_root
from phene_type.schema.validate_constructs import walk_placements

__all__ = [
    "Citation",
    "WideCorpus",
    "DEMOTION_PROTOCOL",
    "check_evidence",
    "citations",
    "composition_claims",
    "default_domains_path",
    "default_verdicts_path",
    "load_wide",
    "subject_of",
    "unclaimed_invariants",
]

#: verdict required by each measure-bound evidence kind (§6.2 rule 2).
_REQUIRED_VERDICT = {"universal": "INVARIANT", "norm": "BANDED", "free": "FREE"}
#: Where the two BOUND aggregate artifacts live.  The resolution order is
#: :func:`phene_type.schema.loader._stratum_root`'s, shared with the corpus
#: and the ledger so the three strata cannot drift apart on layout.  A
#: second, independent copy of that logic is how they drift.  Imported at the
#: top of this module as ``_refdata_root``.
#:
#: ONLY ``verdicts.json`` and ``domains.json`` are ever installed: BOUNDARIES
#: §3 publishes aggregates and provenance, never per-face raw values, and
#: those two are the aggregate half the engine actually binds citations to.

#: The ``reference`` string ``refdata/wide/domains.json`` gives a CONGRUENCE
#: row: a ratio whose denominator is not a frame quantity (cap height, em, the
#: glyph's own width) but the *other* named quantity measured in the same face
#: -- i.e. the row measures "is this the same thing as that one", which is
#: precisely the statement a composition makes in structure.  Matched exactly
#: and read from the sidecar, never inferred from the measure's name.
_CONGRUENCE_REFERENCE = "the second named quantity, in the same face"

#: The demotion protocol, quoted wherever a steering
#: finding is raised -- the checker states the requirement at the moment of
#: the failure rather than leaving it to a document nobody is reading then.
DEMOTION_PROTOCOL = (
    "§3.3's protocol: acting on this finding may change a description's "
    "carrier tokens, never its structure, and the possible change set is "
    "enumerable -- a reference-form swap (observed() -> tunable(), and its "
    "kind-change follow-ons), or a key rename when a measure is renamed.  A "
    "kind change that alters how the value is INDEXED is a value move for "
    "F7's purposes: demoting universal -> norm turns one genome-independent "
    "value into per-class columns, which moves geometry in EVERY genome with "
    "no single value changing, so it needs per-genome F7 entries and the "
    "owner's signature -- each resolved value has been edited.  A row going "
    "FREE turns observed() into tunable(), a new declared DOF, which moves "
    "F6's gated DOF column; that move is part of the same signed act.  A "
    "population re-bind ALONE never edits a description."
)



def default_verdicts_path() -> Path:
    return _refdata_root() / "verdicts.json"


def default_domains_path() -> Path:
    return _refdata_root() / "domains.json"


@dataclass(frozen=True)
class WideCorpus:
    """The wide-corpus evidence base: verdict rows plus the domain sidecar."""

    rows: Mapping[str, Mapping[str, object]]
    #: measure -> domain; ``None`` when ``domains.json`` has not landed yet.
    domains: Mapping[str, str] | None = None
    #: measure -> the glyphs it is *about*, from the same sidecar (§6.2 rule 5).
    #: A ``cross_*`` row names two, and a citation from either of them binds:
    #: the row measures the RELATION, which is exactly what a ``construction:``
    #: or a device ``use:`` claims.
    subjects: Mapping[str, tuple[str, ...]] = ()
    #: measure -> the sidecar's ``reference``: what the row divides BY.  F5's
    #: five dimensions do not read it; :func:`composition_claims` does, to tell
    #: a congruence (``_CONGRUENCE_REFERENCE``) from a frame-relative ratio.
    references: Mapping[str, str] = field(default_factory=dict)
    source: str = ""

    @property
    def has_domains(self) -> bool:
        return self.domains is not None

    def row(self, measure: str) -> Mapping[str, object] | None:
        return self.rows.get(measure)


def _read_subjects(data: object) -> dict[str, tuple[str, ...]]:
    """measure -> declared subject glyphs, where the sidecar states them."""
    body = data.get("measures") if isinstance(data, dict) else None
    if not isinstance(body, dict):
        return {}
    out: dict[str, tuple[str, ...]] = {}
    for measure, entry in body.items():
        if not isinstance(entry, dict):
            continue
        subject = entry.get("subject")
        if isinstance(subject, str):
            out[str(measure)] = (subject,)
        elif isinstance(subject, list):
            out[str(measure)] = tuple(str(item) for item in subject)
    return out


def _read_references(data: object) -> dict[str, str]:
    """measure -> the sidecar's ``reference`` -- the quantity the row divides by.

    Tolerant of the same four envelopes as :func:`_read_domains` (the flat
    ``{measure: domain}`` one simply carries no references), but it never
    raises: a reference is not one of §6.2's five dimensions, so a missing or
    oddly-shaped one must not turn a checkable corpus into a load error.  It
    only ever costs :func:`composition_claims` a claim it would have granted.
    """
    if isinstance(data, list):
        return {str(record["measure"]): record["reference"] for record in data
                if isinstance(record, dict)
                and isinstance(record.get("measure"), str)
                and isinstance(record.get("reference"), str)}
    if not isinstance(data, dict):
        return {}
    for key in ("domains", "measures"):
        if isinstance(data.get(key), dict):
            data = data[key]
            break
    return {str(measure): entry["reference"] for measure, entry in data.items()
            if isinstance(entry, dict)
            and isinstance(entry.get("reference"), str)}


def _read_domains(data: object, where: str) -> dict[str, str]:
    """Read the measure -> domain sidecar, tolerant of its container shape.

    Only ``domains.json``'s content is fixed ("a sidecar mapping every
    measure to its domain"), not its
    envelope, so four shapes are accepted: a flat ``{measure: domain}`` map, a
    ``{"domains": {...}}`` or ``{"measures": {measure: {"domain": ...}}}``
    wrapper, and a verdicts.json-shaped list of records carrying ``measure``
    and ``domain`` keys.
    """
    if isinstance(data, list):
        out = {}
        for index, record in enumerate(data):
            if not isinstance(record, dict) or "measure" not in record:
                raise SchemaError(f"{where}[{index}]: a domain record needs a "
                                  f"'measure' key")
            domain = record.get("domain")
            if not isinstance(domain, str):
                raise SchemaError(f"{where}[{index}]: 'domain' must be a string")
            out[str(record["measure"])] = domain
        return out
    if not isinstance(data, dict):
        raise SchemaError(f"{where}: expected a mapping or a list of records")
    for key in ("domains", "measures"):
        if key in data and isinstance(data[key], dict):
            data = data[key]
            break
    out = {}
    for measure, value in data.items():
        if isinstance(value, str):
            out[str(measure)] = value
        elif isinstance(value, dict) and isinstance(value.get("domain"), str):
            out[str(measure)] = value["domain"]
        elif isinstance(value, (dict, list)):
            continue                       # metadata block, not a measure
        else:
            raise SchemaError(f"{where}/{measure}: expected a domain string")
    return out


def load_wide(verdicts: Path | None = None, domains: Path | None = None
              ) -> WideCorpus:
    """Load ``verdicts.json`` and, if it exists yet, ``domains.json``."""
    verdicts_path = default_verdicts_path() if verdicts is None else Path(verdicts)
    domains_path = default_domains_path() if domains is None else Path(domains)
    raw = json.loads(verdicts_path.read_text(encoding="utf-8"))
    records = raw["measures"] if isinstance(raw, dict) and "measures" in raw else raw
    rows = {str(record["measure"]): record for record in records}
    table = None
    subjects: dict[str, tuple[str, ...]] = {}
    references: dict[str, str] = {}
    if domains_path.exists():
        raw_domains = json.loads(domains_path.read_text(encoding="utf-8"))
        table = _read_domains(raw_domains, str(domains_path))
        subjects = _read_subjects(raw_domains)
        references = _read_references(raw_domains)
    return WideCorpus(rows=rows, domains=table, subjects=subjects,
                      references=references, source=str(verdicts_path))


def subject_of(measure: str, glyphs: Sequence[str]) -> str | None:
    """The glyph a measure is about: its ``<glyph>_`` prefix (§6.2 rule 5).

    Case-sensitive, and only when the prefix names a glyph of the corpus, so
    ``B_upper_widest_v_over_ink_height`` binds to B and
    ``e_aperture_over_x_height`` binds to e: every name puts its subject
    first.  A FONT-level row
    (``font_lc_stem_pm``) names no glyph and is not subject-checked here.  A
    two-subject row's prefix may carry the alternate it was read on
    (``a@double_storey``); the glyph is the part before the ``@``, and the
    sidecar's ``subject`` field -- which names both -- is the authority for
    those rows, so this function is never the one that decides them.
    """
    head = measure.split("_", 1)[0].split("@")[0]
    return head if head in set(glyphs) else None


@dataclass(frozen=True)
class Citation:
    """One evidence tag in its place: who asserts it, and in which domain."""

    glyph: str | None
    where: str
    evidence: Evidence
    domain: str | None = None
    #: A registry entry's evidence is value-free like every
    #: other v2.1 citation, and the number it claims is the entry's own
    #: ``default:`` -- the registry IS observation layer, so the value is
    #: already home and F5's value dimension reads it from there.
    claims: float | None = None
    #: True when this tag rides a GENERATED element -- a symmetry image, or a
    #: whole alternate a ``construction:`` wrote.  Every F5 dimension still binds
    #: except the SUBJECT one: a generated element restates its source's
    #: warrant, so charging W with reading w's row would make the subject rule
    #: fire on inheritance rather than on a citation (§8.0's counting rule,
    #: ledger 19 -- the same rule ``ledger_check._warrant_references`` states in
    #: its own words for the block-level warrants).
    generated: bool = False


def _tags(where: str, tags: Sequence[Evidence], glyph: str | None,
          domain: str | None = None, claims: float | None = None,
          generated: bool = False) -> Iterator[Citation]:
    for index, tag in enumerate(tags):
        suffix = f"[{index}]" if len(tags) > 1 else ""
        yield Citation(glyph, f"{where}{suffix}", tag, domain, claims, generated)


def _alternate_citations(glyph: str, alternate: Alternate, *,
                       derived: bool = False) -> Iterator[Citation]:
    prefix = f"{glyph}/{alternate.name}"
    # The walk is NESTED -- a tunable inside an offset() or a scaled ref is a
    # declaration site and every census must reach it -- and a nesting construct
    # copies its inner value's tags onto itself, so that the sibling
    # `evidence:` form keeps working.  Both together would cite one tag TWICE at
    # one site, so a site dedups by tag identity: the same rule the F6 census
    # uses, for the same reason.
    by_site: dict[str, list[Evidence]] = {}
    for where, value in walk_placements(alternate):
        tags = by_site.setdefault(where, [])
        for tag in value.evidence:
            if not any(tag is other for other in tags):
                tags.append(tag)
    for where, tags in by_site.items():
        yield from _tags(f"{prefix}/{where}", tuple(tags), glyph,
                         generated=any(where.startswith(path)
                                       for path in alternate.generated))
    for name, landmark in sorted(alternate.landmarks.items()):
        assert isinstance(landmark, Landmark)
        yield from _tags(f"{prefix}/landmarks/{name}", landmark.evidence, glyph)
    for edge_id, edge in sorted(alternate.edges.items()):
        base = f"{prefix}/edges/{edge_id}"
        yield from _tags(base, edge.evidence, glyph)
        for _index, _block in enumerate(edge.meets):
            yield from _tags(
                f"{base}/meets" + (f"[{_index}]" if len(edge.meets) > 1 else ""),
                _block.evidence, glyph)
        if edge.same is not None:
            yield from _tags(f"{base}/same/ratio", edge.same.ratio_evidence, glyph,
                             edge.same.ratio_domain)
        if edge.symmetry is not None:
            yield from _tags(f"{base}/symmetry", edge.symmetry.evidence, glyph)
            for override in edge.symmetry.overrides:
                yield from _tags(f"{base}/symmetry/overrides/{override.target}",
                                 override.evidence, glyph)
    for counter_id, counter in sorted(alternate.counters.items()):
        # An aperture's `neutral:` is a declared style DOF, so its
        # §2.9 gate is an ordinary citation and F5 must resolve it.
        neutral = counter.neutral
        if neutral is not None and getattr(neutral, "evidence", ()):
            yield from _tags(f"{prefix}/counters/{counter_id}/neutral",
                             tuple(neutral.evidence), glyph)
    for edge_id, edge in sorted(alternate.edges.items()):
        if edge.camber is not None and edge.camber.evidence:
            yield from _tags(f"{prefix}/edges/{edge_id}/camber",
                             tuple(edge.camber.evidence), glyph)
    if alternate.symmetry is not None:
        yield from _tags(f"{prefix}/symmetry", alternate.symmetry.evidence, glyph)
        for override in alternate.symmetry.overrides:
            yield from _tags(f"{prefix}/symmetry/overrides/{override.target}",
                             override.evidence, glyph)
    for index, relation in enumerate(alternate.relations):
        yield from _tags(f"{prefix}/relations[{index}]", relation.evidence, glyph,
                         relation.domain)
    for use in alternate.uses:
        # A `use:` inside a alternate a `construction:` WROTE is inherited,
        # not asserted -- `quotedblleft` is `quotedblright` turned, and every
        # device its image carries is the source's device carrying the
        # source's warrant.  §8.0's counting rule is exactly this rule for
        # placements; without it here the subject dimension fires on
        # inheritance.
        yield from _tags(f"{prefix}/use/{use.letter}/{use.device}", use.evidence,
                         glyph, generated=derived)
        for override in sorted(use.overrides.values(), key=lambda o: o.target):
            yield from _tags(f"{prefix}/use/{use.letter}/{use.device}/overrides/"
                             f"{override.target}", override.evidence, glyph,
                             generated=derived)


def citations(corpus: Corpus) -> tuple[Citation, ...]:
    """Every evidence tag in the corpus, with its asserting glyph."""
    out: list[Citation] = []
    for name, letter in sorted(corpus.characters.items()):
        assert isinstance(letter, Character)
        for index, claim in enumerate(letter.asserts):
            out.append(Citation(name, f"{name}/asserts[{index}]", claim.evidence))
        if letter.construction is not None:
            out.extend(_tags(f"{name}/construction", letter.construction.evidence,
                             name))
            for override in sorted(letter.construction.overrides.values(),
                                   key=lambda o: o.target):
                out.extend(_tags(f"{name}/construction/overrides/{override.target}",
                                 override.evidence, name))
        for _, alternate in sorted(letter.alternates.items()):
            out.extend(_alternate_citations(
                name, alternate, derived=letter.construction is not None))
    for role, entries in sorted(corpus.registry.params.items()):
        for name, spec in sorted(entries.items()):
            # §6.1: a registry entry cites its subjects once and has no
            # asserting glyph, so the subject dimension does not bind here.
            #
            # And no VALUE either: the number is ``genomes/base.yaml``'s.
            # What F5 checks here is the warrant itself: that the row exists
            # and carries the verdict the tag claims.
            out.extend(_tags(f"params.yaml/{role}/{name}", spec.evidence, None))
    for name, table in sorted(corpus.registry.classtables.items()):
        # A registry entry cites its subjects once; it has no asserting glyph,
        # so §6.2's subject dimension does not bind (its consumers carry their
        # own scope note instead).
        out.extend(_tags(f"params.yaml/classtables/{name}", table.evidence, None))
    return tuple(out)


def _check_one(citation: Citation, wide: WideCorpus, glyphs: Sequence[str],
               out: list[Diagnostic], ledger: object = None) -> None:
    def ledger_value(key: str) -> float | None:
        row = ledger.get(key) if ledger is not None else None
        return None if row is None else row.value

    tag = citation.evidence
    where = citation.where
    if not tag.is_measure_bound:
        return
    measure = tag.measure or ""
    row = wide.row(measure)
    # 1. existence
    if row is None:
        out.append(Diagnostic(
            "error", "evidence-unknown-measure", where,
            f"{tag.kind}({measure}) names no row of the wide corpus; the claim "
            f"is illegal until a probe measures it -- until then the honest tag "
            f"is provisional(\"<what settles it>\") (§6.2 rule 1)"))
        return
    # 2. verdict
    verdict = str(row.get("verdict", ""))
    required = _REQUIRED_VERDICT[tag.kind]
    if verdict != required:
        # A citation whose row has moved verdict is
        # a STEERING finding -- what kind of claim the corpus may make about
        # this quantity has changed -- never an identity finding.  The triage
        # class says so by name, and the message carries the protocol.
        out.append(Diagnostic(
            "error", "steering-update", where,
            f"{tag.kind}({measure}) requires a {required} row; the wide corpus "
            f"says {verdict}"
            + (" -- a BANDED value is a class value (§6.4), not a per-glyph "
               "literal" if verdict == "BANDED" and tag.kind == "universal"
               else "")
            + ".  " + DEMOTION_PROTOCOL))
    # 3. value
    if tag.kind in ("universal", "norm"):
        mean = row.get("mean")
        tolerance = row.get("tol")
        if tag.style_class is not None:
            classes = row.get("classes")
            entry = classes.get(tag.style_class) if isinstance(classes, dict) else None
            if entry is None:
                out.append(Diagnostic(
                    "error", "evidence-unknown-class-row", where,
                    f"{measure} has no row for class {tag.style_class!r}"))
                mean = None
            else:
                mean = entry.get("mean")
        claimed = tag.value
        if claimed is None:
            claimed = citation.claims
        if claimed is None:
            # The tag is value-free and the claimed value
            # lives on the ledger row it keys.  F5's value dimension is
            # unchanged -- it just reads the number from its new home.
            claimed = ledger_value(measure)
        if isinstance(mean, (int, float)) and isinstance(tolerance, (int, float)) \
                and claimed is not None:
            deviation = abs(float(claimed) - float(mean))
            if deviation > float(tolerance):
                out.append(Diagnostic(
                    "error", "evidence-value-out-of-tolerance", where,
                    f"{measure} asserts {claimed} but measures "
                    f"{float(mean):.4f} +/- {float(tolerance)} "
                    f"(off by {deviation:.4f})"))
    # 4. domain
    if wide.has_domains:
        assert wide.domains is not None
        true_domain = wide.domains.get(measure)
        if true_domain is None:
            out.append(Diagnostic(
                "warning", "evidence-domain-unknown", where,
                f"domains.json carries no domain for {measure}"))
        else:
            if tag.domain is not None and tag.domain != true_domain:
                out.append(Diagnostic(
                    "error", "evidence-domain-mismatch", where,
                    f"the tag claims domain {tag.domain!r}; {measure} measures "
                    f"{true_domain!r}"))
            claimed = citation.domain
            if (claimed is not None and claimed != true_domain
                    and tag.note is None):
                out.append(Diagnostic(
                    "error", "evidence-domain-mismatch", where,
                    f"the construct works in domain {claimed!r} and cites a "
                    f"{true_domain!r} measurement; where the two legitimately "
                    f"coincide for this glyph, say so in note: (§3.5, B3c)"))
    # 5. subject
    if citation.glyph is None:
        return                       # registry entry: no asserting glyph to bind
    if citation.generated:
        # §8.0's counting rule (ledger 19): a generated element RESTATES its
        # source's warrant -- W's vertices are w's one declaration, reframed --
        # so binding the subject here would make the rule fire on inheritance
        # rather than on a citation, and would demand a probe of W for a fact
        # measured on w.  The other four dimensions above still bind: what is
        # exempt is *who is asserting*, not *whether the claim is true*.  This
        # is the same exemption ``ledger_check._warrant_references`` already
        # applies to the block-level warrants, said here for the placement ones.
        return
    declared = wide.subjects.get(measure)
    if declared:
        # The sidecar states which glyphs a row is about, and a cross-glyph row
        # names two: a citation from either end binds, because the row measures
        # the RELATION between them -- which is the claim a construction: or a
        # device use: makes (§6.2 rule 5, §5.1).  A subject may be QUALIFIED by
        # the alternate it is measured on (`a@double_storey`); the glyph is
        # the part before the qualifier, and a citation
        # from that glyph binds whichever alternate the row was read on.
        if any(citation.glyph == name.split("@")[0] for name in declared):
            return
        out.append(Diagnostic(
            "error", "evidence-subject-mismatch", where,
            f"{citation.glyph} cites {measure}, which measures "
            f"{list(declared)}; a claim about a glyph the row does not measure "
            f"is a hypothesis and must be spelled provisional(...) (§6.2 rule 5)"))
        return
    subject = subject_of(measure, glyphs)
    if subject is None:
        out.append(Diagnostic(
            "warning", "evidence-subject-unbound", where,
            f"{measure} names no glyph subject, so §6.2's subject binding "
            f"cannot be checked for this citation"))
    elif subject != citation.glyph:
        out.append(Diagnostic(
            "error", "evidence-subject-mismatch", where,
            f"{citation.glyph} cites {measure}, which measures {subject}; a "
            f"cross-subject claim is a hypothesis and must be spelled "
            f"provisional(\"does {citation.glyph}'s co-vary with {subject}'s?\") "
            f"(§6.2 rule 5)"))


def check_evidence(corpus: Corpus, wide: WideCorpus | None = None
                   ) -> tuple[Diagnostic, ...]:
    """F5: re-resolve every citation against the wide corpus."""
    if wide is None:
        wide = load_wide()
    out: list[Diagnostic] = []
    if not wide.has_domains:
        out.append(Diagnostic(
            "warning", "evidence-domains-missing", "refdata/wide/domains.json",
            "the measure-domain sidecar has not landed yet; the "
            "domain dimension of §6.2 is skipped, not passed"))
    glyphs = sorted(corpus.characters)
    ledger = getattr(corpus, "observations", None)
    for citation in citations(corpus):
        _check_one(citation, wide, glyphs, out, ledger)
    # An `envelope:` declaration is "a readable,
    # provenance-carrying cache, not a second source of truth", and F5
    # "re-derives them from the row and fails on drift".  Same gate, same run:
    # the declarations are citations of a population rather than of a value,
    # and there is no reason for them to be checked anywhere else.
    from phene_type.schema.envelopes import registry_envelope_findings

    out.extend(registry_envelope_findings(corpus, wide))
    return tuple(sorted(out))


def _composition_sources(letter: Character) -> tuple[frozenset[str], bool]:
    """What a glyph is composed OUT OF, and whether it repeats one device.

    Both §5 composition channels count and neither outranks the other: a
    whole-glyph ``construction:`` names the source FORM it is a transform of
    (parenright is parenleft mirrored), and every ``use:`` names the glyph that
    exports the device it welds in (colon uses period's ``dot``).  A ``use:``
    inside a alternate a ``construction:`` wrote is deliberately NOT filtered out
    here the way :func:`_alternate_citations` filters it: §8.0's counting rule
    stops a generated element being charged for its source's *evidence*, and
    this function is counting structure, which the image genuinely has.

    The second value is the ``as:`` case -- the same ``(letter, device)`` pair
    instantiated more than once in one glyph.  That is what lets a glyph claim
    a congruence between its OWN two instances (colon's upper dot over its
    lower one) rather than with another glyph, and the rename map is exactly
    the construct that made a second instantiation expressible.
    """
    sources: set[str] = set()
    instances: Counter[tuple[str, str]] = Counter()
    for alternate in letter.alternates.values():
        for use in alternate.uses:
            sources.add(use.letter)
            instances[(use.letter, use.device)] += 1
    if letter.construction is not None:
        sources.add(letter.construction.from_letter)
    return frozenset(sources), any(count > 1 for count in instances.values())


def composition_claims(corpus: Corpus, wide: WideCorpus) -> dict[str, tuple[str, ...]]:
    """measure -> the composition sites that claim it (a composition IS a claim).

    The composition-claim rule, report-only and confined to the reverse
    direction.  BOUNDARIES §2.1 puts the identity claim in "the relation's
    existence in the description" and the number in the ledger, so
    when colon welds period's ``dot`` twice, the description has already
    asserted *colon's dots are period's dot, and each other's* -- and
    ``colon_lower_over_period_height_ratio`` is the wide corpus agreeing.  An
    ``asserts:`` tag beside it would file one claim twice.

    A glyph C claims row R when C composes something and all of:

    1. R's subject is C (:func:`subject_of`);
    2. R is a CONGRUENCE row -- domain ``length-ratio`` AND the sidecar's
       reference is ``_CONGRUENCE_REFERENCE``.  Read from the sidecar, so a row
       divided by a frame quantity (``quotedblright_over_em_*``) never binds;
    3. ``_over_`` survives stripping the ``C_`` prefix -- the row is a ratio of
       two NAMED quantities.  ``quoteleft_taper_ratio`` is a self-taper: one
       shape's own proportion, which no composition asserts;
    4. the name does not say ``advance``.  ARCHITECTURE §9 gives spacing to the
       engine, not to the description: welding period's dot into colon says
       nothing about how much room colon takes, so an advance ratio stays
       unclaimed and keeps needing its own warrant;
    5. and the denominator names either one of C's sources (the CROSS
       congruence: ``parenright_over_parenleft_span_ratio``), or -- when C
       repeats a device -- a quantity that is not any glyph's name, which is
       C's own second instance (the SELF congruence:
       ``colon_upper_over_lower_dot_*``).

    Deliberately NOT claimed, and each is the rule working rather than a gap:
    ``i_tittle_over_period_*`` (i composes nothing; j composes i's tittle, but
    the row's subject is i, so j is not asked and i cannot answer),
    ``apostrophe_over_quoteright_*`` (the corpus REFUSES that composition, and
    a refusal is not a claim), ``emdash_over_endash_ink_width_ratio`` (emdash
    composes hyphen's dash, not endash -- a shared source is not a derivation),
    and every ``*_advance_ratio``.
    """
    glyphs = sorted(corpus.characters)
    names = set(glyphs)
    out: dict[str, list[str]] = {}
    for glyph in glyphs:
        sources, repeated = _composition_sources(corpus.characters[glyph])
        if not sources:
            continue
        for measure in wide.rows:
            if subject_of(measure, glyphs) != glyph:
                continue
            if (wide.domains or {}).get(measure) != "length-ratio":
                continue
            if wide.references.get(measure) != _CONGRUENCE_REFERENCE:
                continue
            rest = measure[len(glyph):]
            if "_over_" not in rest or "advance" in measure:
                continue
            denominator = rest.split("_over_", 1)[1]
            head = denominator.split("_", 1)[0]
            cross = head in sources or any(denominator.startswith(f"{name}_")
                                           for name in sources)
            if cross or (repeated and head not in names):
                out.setdefault(measure, []).append(glyph)
    return {measure: tuple(sites) for measure, sites in sorted(out.items())}


def unclaimed_invariants(corpus: Corpus, wide: WideCorpus | None = None
                         ) -> tuple[str, ...]:
    """F5's reverse direction, report-only: INVARIANT rows no file asserts."""
    if wide is None:
        wide = load_wide()
    claimed = {citation.evidence.measure for citation in citations(corpus)
               if citation.evidence.measure}
    # The composition-claim ruling: structure asserts too (see above).  Only
    # this direction reads it -- check_evidence never consults it, because a
    # composition carries no value to re-check.
    claimed |= set(composition_claims(corpus, wide))
    return tuple(sorted(measure for measure, row in wide.rows.items()
                        if str(row.get("verdict")) == "INVARIANT"
                        and measure not in claimed))
