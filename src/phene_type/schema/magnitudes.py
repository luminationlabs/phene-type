"""F10 -- the no-magnitudes gate.

> A character description carries structure, relations, and named
> feature-generic degrees of freedom -- and no magnitudes.  Every magnitude
> lives in the observation layer or in a genome.

**Magnitude**, precisely: an authored numeric scalar stating a *continuous
quantity*.  Two numeric families are not magnitudes and stay legal:

1. **Frame-structural values** -- ``0.0``, ``0.5``, ``1.0`` and the symbolic
   refs.  The exemption is about what a number *means*, never about the
   numeral: a tunable whose neutral happens to be 0.0 (M's ``vertex_depth``)
   is still a quantity, still counted, still relocated.
2. **Cardinalities** -- codepoints, counter counts, terminal counts,
   ``through``-list arities.  Counting is topology; measuring is magnitude.

``near:`` hints are not exempt (§0.4): three of six hints place ink, so a
hint component is a value like any other and this walk sees it.

Two independent halves:

*Parser half* (:func:`magnitudes`) walks every authored scalar of the loaded
model, reading the **authored** body only -- ``alternate.generated`` is skipped,
ledger 19's rule unchanged -- and reports the path of anything numeric that is
neither frame value nor joined from the ledger.

*Grep half* (:func:`grep_magnitudes`), defense in depth: a comment-stripped
regex sweep of the description files for numeric tokens outside the exempt
syntactic positions.  It shares no code with the parser half on purpose.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Sequence

from phene_type.model.description import Corpus, Character, Alternate
from phene_type.model.errors import Diagnostic
from phene_type.model.placement import DIRECTION_WORDS, PlacementValue
from phene_type.model.placement_constructs import NearHint, OnEdge, ScaledRef, Tunable
from phene_type.schema.validate_constructs import walk_placements

__all__ = [
    "FRAME_NUMBERS",
    "Magnitude",
    "check_magnitudes",
    "grep_magnitudes",
    "grep_source",
    "registry_magnitudes",
    "is_frame_number",
    "magnitudes",
]

#: §0.1 item 1 -- the frame: the ink limits and the structural centre.
FRAME_NUMBERS = (0.0, 0.5, 1.0)


def is_frame_number(value: float, tolerance: float = 1e-9) -> bool:
    return any(abs(value - frame) <= tolerance for frame in FRAME_NUMBERS)


@dataclass(frozen=True)
class Magnitude:
    """One authored magnitude, with the carrier kind that spelled it."""

    where: str
    value: float
    carrier: str


def _emit(where: str, value: float | None, carrier: str, origin: object,
          frame_exempt: bool = True) -> Iterator[Magnitude]:
    """One numeric carrier, if it is an authored magnitude.

    ``frame_exempt`` is §0.1 item 1 and applies to **positions**: a placement
    or a hint component at 0.0 / 0.5 / 1.0 names a frame limit or the
    structural centre, which is structure.  It deliberately does NOT apply to
    a declared neutral, a claim-value or a ratio: a placement ``v: 0.5`` *is*
    the centre; a neutral of 0.5
    is a measurement-shaped choice that could have been 0.53.
    """
    if value is None or origin is not None:
        return
    if frame_exempt and is_frame_number(float(value)):
        return
    yield Magnitude(where, float(value), carrier)


def _evidence_magnitudes(where: str, tags: Sequence[object]
                         ) -> Iterator[Magnitude]:
    """Claim-values riding evidence tags (§7.2's sixth family)."""
    for index, tag in enumerate(tags):
        value = getattr(tag, "value", None)
        if value is None or getattr(tag, "joined", False):
            continue
        suffix = f"[{index}]" if len(tags) > 1 else ""
        yield from _emit(f"{where}/evidence{suffix}", value, "evidence-value",
                         None, frame_exempt=False)


def _placement_magnitudes(prefix: str, where: str, value: PlacementValue,
                          seen_hints: set[object] | None = None
                          ) -> Iterator[Magnitude]:
    at = f"{prefix}/{where}"
    if value.kind == "number":
        if (value.source or "") in DIRECTION_WORDS:
            # §3.9: `vertical` names a frame DIRECTION, exactly as `top` names
            # a frame limit -- structure addressed by token, and the 90 it
            # parses to is the frame's own number rather than a measurement.
            # It is the disposition `angle: vertical` has carried since v2,
            # where the word survives as a `kind` and never reaches an emitter.
            return
        yield from _emit(at, value.number, "placement", value.origin)
    elif value.kind == "tunable" and isinstance(value.form, Tunable):
        yield from _emit(f"{at}/neutral", value.form.default, "tunable-neutral",
                         value.form.origin, frame_exempt=False)
    elif value.kind == "scaled" and isinstance(value.form, ScaledRef):
        yield from _emit(f"{at}/times", value.form.times, "scaled-times",
                         value.form.times_origin, frame_exempt=False)
    elif value.kind == "on" and isinstance(value.form, OnEdge):
        near = value.form.near
        # ``at: on(e, near: ...)`` parses once and lands on BOTH axes, so the
        # hint is one authored pair however many placements carry it.
        token = (at.rsplit("/", 1)[0], near)
        if (isinstance(near, NearHint) and near.compass is None
                and (seen_hints is None or token not in seen_hints)):
            if seen_hints is not None:
                seen_hints.add(token)
            yield from _emit(f"{at}/near/h", near.h, "near-hint", near.h_origin)
            yield from _emit(f"{at}/near/v", near.v, "near-hint", near.v_origin)
    yield from _evidence_magnitudes(at, tuple(value.evidence))


def _alternate_magnitudes(prefix: str, alternate: Alternate) -> Iterator[Magnitude]:
    seen: set[int] = set()
    hints: set[object] = set()
    for where, value in walk_placements(alternate):
        # §8.0's counting rule: the census reads the AUTHORED body.
        if any(where.startswith(generated) for generated in alternate.generated):
            continue
        if id(value) in seen:
            continue
        seen.add(id(value))
        yield from _placement_magnitudes(prefix, where, value, hints)
    for counter_id, counter in sorted(alternate.counters.items()):
        neutral = counter.neutral
        if isinstance(neutral, Tunable):
            yield from _emit(f"{prefix}/counters/{counter_id}/neutral",
                             neutral.default, "tunable-neutral", neutral.origin,
                             frame_exempt=False)
    for edge_id, edge in sorted(alternate.edges.items()):
        base = f"{prefix}/edges/{edge_id}"
        if edge.camber is not None:
            tunable = edge.camber.tunable
            if isinstance(tunable, Tunable):
                yield from _emit(f"{base}/camber", tunable.default,
                                 "tunable-neutral", tunable.origin,
                                 frame_exempt=False)
            else:
                yield from _emit(f"{base}/camber", edge.camber.ratio, "camber",
                                 edge.camber.origin, frame_exempt=False)
            yield from _evidence_magnitudes(f"{base}/camber",
                                            tuple(edge.camber.evidence))
        if edge.angle is not None:
            tunable = edge.angle.tunable
            if isinstance(tunable, Tunable):
                yield from _emit(f"{base}/angle", tunable.default,
                                 "tunable-neutral", tunable.origin,
                                 frame_exempt=False)
            elif edge.angle.kind == "degrees":
                yield from _emit(f"{base}/angle", edge.angle.degrees, "angle",
                                 None, frame_exempt=False)
        if edge.same is not None:
            yield from _emit(f"{base}/same/ratio", edge.same.ratio_value,
                             "same-ratio", edge.same.ratio_origin,
                             frame_exempt=False)
            yield from _evidence_magnitudes(f"{base}/same/ratio",
                                            tuple(edge.same.ratio_evidence))
        if edge.stack is not None:
            for field in ("gap", "size", "axis"):
                item = getattr(edge.stack, field)
                if isinstance(item, PlacementValue):
                    yield from _placement_magnitudes(
                        base, f"stack/{field}", item)
        yield from _evidence_magnitudes(base, tuple(edge.evidence))
        for _index, _block in enumerate(edge.meets):
            _at = (f"{base}/meets"
                   + (f"[{_index}]" if len(edge.meets) > 1 else ""))
            yield from _evidence_magnitudes(_at, tuple(_block.evidence))
            if _block.around is not None:
                yield from _placement_magnitudes(_at, "around", _block.around)
            if _block.share is not None:
                yield from _placement_magnitudes(_at, "share", _block.share)
    for index, relation in enumerate(alternate.relations):
        at = f"{prefix}/relations[{index}]"
        yield from _emit(f"{at}/value", relation.value, "relation-value",
                         relation.value_origin, frame_exempt=False)
        yield from _evidence_magnitudes(at, tuple(relation.evidence))
    for name, landmark in sorted(alternate.landmarks.items()):
        yield from _evidence_magnitudes(f"{prefix}/landmarks/{name}",
                                        tuple(landmark.evidence))
    if alternate.symmetry is not None:
        yield from _evidence_magnitudes(f"{prefix}/symmetry",
                                        tuple(alternate.symmetry.evidence))
        for override in alternate.symmetry.overrides:
            yield from _evidence_magnitudes(
                f"{prefix}/symmetry/overrides/{override.target}",
                tuple(override.evidence))


def _letter_magnitudes(name: str, letter: Character) -> Iterator[Magnitude]:
    for index, claim in enumerate(letter.asserts):
        yield from _evidence_magnitudes(f"{name}/asserts[{index}]",
                                        (claim.evidence,))
    if letter.construction is not None:
        yield from _evidence_magnitudes(f"{name}/construction",
                                        tuple(letter.construction.evidence))
        for override in sorted(letter.construction.overrides.values(),
                               key=lambda o: o.target):
            yield from _evidence_magnitudes(
                f"{name}/construction/overrides/{override.target}",
                tuple(override.evidence))
    for alternate_name, alternate in sorted(letter.alternates.items()):
        yield from _alternate_magnitudes(f"{name}/{alternate_name}", alternate)


def magnitudes(corpus: Corpus) -> tuple[Magnitude, ...]:
    """F10's parser half: every authored magnitude in the description layer."""
    out: list[Magnitude] = []
    for name, letter in sorted(corpus.characters.items()):
        if letter.advance_only:
            continue
        out.extend(_letter_magnitudes(name, letter))
    return tuple(out)


# ---------------------------------------------------------------------------
# the grep half (defense in depth)
# ---------------------------------------------------------------------------

#: Keys whose numeric value is a cardinality, not a magnitude (§0.1 item 2).
_CARDINALITY_KEYS = ("codepoint", "version", "counters", "terminals",
                     "inflections")
#: A numeric token.  ``§2.9`` is a section reference, not a magnitude, so
#: the section sign joins the negative lookbehind alongside word
#: characters and the decimal point.
_TOKEN = re.compile(r"(?<![\w.\u00a7])-?\d+(?:\.\d+)?")


def strip_comment(line: str) -> str:
    """Everything before an unquoted ``#``."""
    quote: str | None = None
    for index, char in enumerate(line):
        if quote is not None:
            if char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char == "#" and (index == 0 or line[index - 1] in " \t"):
            return line[:index]
    return line


def _mask_prose(line: str) -> str:
    """Everything outside a comment and outside a quoted scalar.

    :func:`strip_comment`'s rule, plus the strings.  A ``doc:`` string is
    PROSE the loader parses as one scalar -- "measured 0.87-0.91", "13-17%
    less ink", "153 of 156 readings" -- and digits inside it are quantities
    the entry *talks about*, exactly as digits inside a ``#`` comment are.
    §0.1's magnitude is *an authored numeric scalar stating a continuous
    quantity*, and a sentence is not a scalar.  BOUNDARIES §7 already treats a
    body string as prose in the same way for face names.
    """
    out: list[str] = []
    quote: str | None = None
    for index, char in enumerate(line):
        if quote is not None:
            out.append(" ")
            if char == quote:
                quote = None
            continue
        if char in "\"'":
            quote = char
            out.append(" ")
            continue
        if char == "#" and (index == 0 or line[index - 1] in " \t"):
            break
        out.append(char)
    return "".join(out)


def registry_magnitudes(path: Path) -> tuple[Magnitude, ...]:
    """F10, pointed at ``corpus/params.yaml`` -- the registry's ratchet.

    The registry is corpus data, which ``docs/BOUNDARIES.md`` §1 calls *"the
    essence layer; number-free (F10)"*, so the count this reports must be
    **zero**: the defaults are
    ``genomes/base.yaml``'s, the envelopes' ranges are read from the bound
    artifact through ``observations/envelopes.yaml``, and the class tables are
    ``kind: norm`` rows of the ledger.  What is left is names, types, stages,
    bridges and enum words.

    Both halves, as everywhere else in this module.  The parser half walks the
    loaded body and reports any numeric scalar wherever it sits; the grep half
    sweeps the text with comments AND quoted strings masked, so the two share
    no code and a rewrite that fooled one would have to fool the other.
    """
    import yaml as _yaml                                   # local: cost

    if not path.is_file():
        return ()
    text = path.read_text(encoding="utf-8")
    out: list[Magnitude] = []

    def walk(node: object, where: str) -> None:
        if isinstance(node, bool):
            return
        if isinstance(node, (int, float)):
            out.append(Magnitude(where, float(node), "registry"))
        elif isinstance(node, dict):
            for key, value in node.items():
                walk(value, f"{where}/{key}")
        elif isinstance(node, (list, tuple)):
            for index, value in enumerate(node):
                walk(value, f"{where}[{index}]")

    walk(_yaml.safe_load(text) or {}, path.name)
    for number, line in enumerate(text.splitlines()):
        for match in _TOKEN.finditer(_mask_prose(line)):
            token = match.group()
            if token.endswith("."):
                continue
            out.append(Magnitude(f"{path.name}:{number + 1}", float(token),
                                 "registry-grep"))
    return tuple(out)


def grep_source(name: str, text: str) -> tuple[Magnitude, ...]:
    """F10's grep half over one description's **text**, already in hand.

    The sweep is textual by definition, so its input is source text and not a
    path: a caller holding a loaded corpus passes each letter's
    ``source_text`` (captured when the file was read) rather than re-opening
    the file, and a caller holding only paths goes through
    :func:`grep_magnitudes`.  ``name`` is what the finding is reported
    against, which is the file's base name.
    """
    out: list[Magnitude] = []
    for number, line in enumerate(text.splitlines()):
        body = strip_comment(line)
        key = body.split(":", 1)[0].strip().lstrip("- ")
        if key in _CARDINALITY_KEYS:
            continue
        for match in _TOKEN.finditer(body):
            token = match.group()
            if token.endswith("."):
                continue
            value = float(token)
            if is_frame_number(value):
                continue
            out.append(Magnitude(f"{name}:{number + 1}", value, "grep"))
    return tuple(out)


def grep_magnitudes(paths: Sequence[Path]) -> tuple[Magnitude, ...]:
    """F10's grep half: numeric tokens surviving a comment-stripped sweep."""
    out: list[Magnitude] = []
    for path in sorted(paths):
        out.extend(grep_source(path.name, path.read_text(encoding="utf-8")))
    return tuple(out)


def check_magnitudes(corpus: Corpus, *, gate: bool = False,
                     registry: Path | None = None
                     ) -> tuple[Diagnostic, ...]:
    """F10, as diagnostics.

    Both the descriptions and the REGISTRY are walked, and the finding class
    says which layer the number is in, because the relocation differs.
    A description's magnitude goes to the ledger; a registry's goes to the
    base genome (a default), to ``observations/envelopes.yaml`` (a population
    range) or to a ledger ``norm`` row (a class table).
    """
    severity = "error" if gate else "warning"
    out = [Diagnostic(
        severity, "description-magnitude", item.where,
        f"{item.value} is an authored magnitude on a {item.carrier}; a "
        f"description carries no magnitudes -- relocate it to the observation "
        f"ledger and reference the row (F10)")
        for item in magnitudes(corpus)]
    if registry is None:
        from phene_type.schema import loader
        registry = loader.corpus_root() / "params.yaml"
    out.extend(Diagnostic(
        severity, "registry-magnitude", item.where,
        f"{item.value} is a number in the parameter registry; the registry "
        f"declares that a freedom exists -- its name, type, stage, bridge and "
        f"enum words -- and states no value (BOUNDARIES §1).  A default "
        f"belongs in genomes/base.yaml, a population range in "
        f"observations/envelopes.yaml, a class table's rows in the ledger")
        for item in registry_magnitudes(registry))
    return tuple(out)
