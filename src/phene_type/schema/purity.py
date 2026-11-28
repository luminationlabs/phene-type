"""F13 -- identity-layer purity.

v2.1's rule has a corollary the suite can check directly: if every magnitude
lives in the observation layer, then the *identity* layer is number-free by
construction, and the residual numerics of the description layer are a short
enumerable list.  F13 is that check, in three parts.

(a) **The identity layer carries only cardinalities and role names.**
    ``identity.yaml`` and ``alternate-conflicts.yaml`` state what a letter IS -- role
    multisets, counter counts, terminal counts, inflection counts -- and
    counting things is topology.  A ratio, a position or a band in either file
    would be a magnitude wearing identity's clothes.

(b) **§8's residual list is exhaustive.**  The corpus-wide numeric sweep
    matches only the exempt positions: frame values, cardinalities, and
    comments.  This is F10's grep half pointed at the whole corpus rather than
    at the description files alone.

(c) **No ``universal()`` claim stands without its INVARIANT-verdict row**, and
    the failure class for a broken one is ``steering-update`` (§3.3) -- a
    statement about steering, never about identity.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from phene_type.model.description import Corpus
from phene_type.model.errors import Diagnostic
from phene_type.schema.evidence_check import (
    DEMOTION_PROTOCOL,
    WideCorpus,
    citations,
    load_wide,
)
from phene_type.schema.magnitudes import (
    grep_magnitudes,
    grep_source,
    is_frame_number,
)

__all__ = ["DESCRIPTION_FOLDERS", "IDENTITY_FILES", "check_identity_purity",
           "description_sources", "identity_numerics"]

#: The folders the corpus-wide residual sweep covers (§8's residual list).
DESCRIPTION_FOLDERS = ("uppercase", "lowercase", "digits")


def description_sources(corpus: Corpus, root: Path
                        ) -> tuple[tuple[str, str], ...]:
    """``(file name, source text)`` for every description the sweep covers.

    The text comes from the corpus the caller already loaded --
    ``Character.source_text`` is captured when the file is read -- so a build
    does not re-open the description files to regex them a second time.  The
    fallback to disk is for a corpus assembled by hand, whose letters carry no
    source text.
    """
    out: list[tuple[str, str]] = []
    covered = {str(root / folder) for folder in DESCRIPTION_FOLDERS}
    missing = False
    for _, letter in sorted(corpus.characters.items()):
        path = Path(letter.source_path) if letter.source_path else None
        if path is None or str(path.parent) not in covered:
            continue
        if not letter.source_text:
            missing = True
            break
        out.append((path.name, letter.source_text))
    if missing or not out:
        return tuple((path.name, path.read_text(encoding="utf-8"))
                     for folder in DESCRIPTION_FOLDERS
                     for path in sorted((root / folder).glob("*.yaml")))
    return tuple(sorted(out))

#: The identity layer's files.  Both are gated by (a).
IDENTITY_FILES = ("identity.yaml", "alternate-conflicts.yaml")


def identity_numerics(root: Path) -> tuple[tuple[str, float], ...]:
    """Every numeric token in the identity layer that is not a cardinality.

    A cardinality is a non-negative whole number: counters, terminals,
    inflections, arities.  Anything fractional or signed is a magnitude, and
    identity does not have those.
    """
    out: list[tuple[str, float]] = []
    for name in IDENTITY_FILES:
        path = root / name
        if not path.exists():
            continue
        for item in grep_magnitudes([path]):
            if item.value >= 0 and float(item.value).is_integer():
                continue                      # a count, not a measurement
            out.append((item.where, item.value))
    return tuple(out)


def _universal_claims(corpus: Corpus, wide: WideCorpus) -> Iterator[Diagnostic]:
    for citation in citations(corpus):
        tag = citation.evidence
        if tag.kind != "universal":
            continue
        row = wide.row(tag.measure or "")
        verdict = str(row.get("verdict", "")) if row is not None else "absent"
        if verdict == "INVARIANT":
            continue
        yield Diagnostic(
            "error", "steering-update", citation.where,
            f"universal({tag.measure}) claims a fact every observed face "
            f"draws; the bound artifact says {verdict}.  " + DEMOTION_PROTOCOL)


def check_identity_purity(corpus: Corpus, root: Path,
                          wide: WideCorpus | None = None,
                          *, gate: bool = True) -> tuple[Diagnostic, ...]:
    """F13, as diagnostics."""
    severity = "error" if gate else "warning"
    out: list[Diagnostic] = []
    for where, value in identity_numerics(root):
        out.append(Diagnostic(
            severity, "identity-magnitude", where,
            f"{value} is a magnitude in the identity layer; identity carries "
            f"cardinalities and role names only (§9 F13a)"))
    swept: list[object] = []
    for name, text in description_sources(corpus, root):
        swept.extend(grep_source(name, text))
    for item in swept:
        out.append(Diagnostic(
            severity, "residual-numeric", item.where,
            f"{item.value} survives the corpus-wide sweep; §8's residual list "
            f"is frame values, cardinalities and comments, and nothing else "
            f"(§9 F13b)"))
    if wide is None:
        wide = load_wide()
    out.extend(_universal_claims(corpus, wide))
    return tuple(sorted(out))


def is_cardinality(value: float) -> bool:
    return value >= 0 and float(value).is_integer() and not is_frame_number(value)
