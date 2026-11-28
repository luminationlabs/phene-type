"""The face-name gate: exactly one file in the tree names a face.

Extending BOUNDARIES §2 rule 6 ("no face carries weight because it is
preferred or popular") and §3 ("aggregates + provenance, never
per-font-per-feature values").  The rule, as AGENTS.md states it:

    **Never name a reference font outside ``refdata/fonts.yaml``** -- not in
    source, tests, documentation, a generated artifact, the ignore rules or
    the CI workflow.  Refer to a face by its ROLE ("grotesque-representative",
    "the drop-in group", ...), resolved through the selection rule at run
    time; and where a tracked artifact has to point at one particular face --
    a verdict row's extreme faces, a drop-in table's columns -- by the
    neutral ``id`` (``face-NN``) the manifest gives it
    (:func:`phene_type.model.population.face_ids`).

There is no residue ledger and no exemption: every file git would publish --
tracked, or untracked and not ignored -- is scanned, ``docs/research/``'s
dated records and the refdata artifacts included, and the only file allowed a
hit is the manifest.  A file git ignores is not part of the tree and is not
scanned (the per-face caches the tools write beside the fonts are keyed by
the manifest's own key, which is the face's name, and that is why they are
ignored).

The gate runs on every change, not only before a release: a name lands in a
comment as easily as in a value.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from phene_type.model import population

REPO = Path(__file__).resolve().parents[1]
#: The one tracked file that names a face: the font manifest.
MANIFEST = REPO / "refdata" / "fonts.yaml"
MANIFEST_REL = "refdata/fonts.yaml"

#: The roots the retired-vocabulary rule binds.  ``docs`` is the NORMATIVE
#: docs only -- ``docs/*.md`` -- because ``docs/research/`` is dated history
#: and quotes the old words.
ROOTS = ("src", "tools", "tests", "corpus", "genomes")

#: Suffixes that hold no prose or code (a render, a font, a cache).
_BINARY = {".png", ".jpg", ".pyc", ".ttf", ".otf", ".ttc", ".woff", ".woff2"}


# ---------------------------------------------------------------------------
# the alphabet
# ---------------------------------------------------------------------------

#: The alphabet is the LEDGER GATE's alphabet, read from the same manifest by
#: the same function (:func:`phene_type.model.population.face_names`), so the
#: two halves of the rule cannot drift apart: what a ledger row may not say is
#: what a file may not say.  It holds every spelling the manifest gives a
#: face: its key, its family, the name a family carries in parentheses, and
#: its file's name with and without the extension.
#:
#: One manifest name is also this project's own core vocabulary, and the
#: collision is total: ``Junction`` is a face in the population AND the name of
#: the resolver's junction primitive (:class:`phene_type.model.resolved.
#: Junction`), used hundreds of times with no reference to any face.  Nothing
#: in the token distinguishes the two, so the gate would either fire on every
#: junction in the engine or let this one face through; it lets the face
#: through, and says so.  This is a COLLISION, not an exemption: a name is
#: here only because the codebase already used the word for something else,
#: never because a face is wanted in prose.
COLLISIONS = population.COLLISIONS


def face_names() -> tuple[str, ...]:
    """Every name a population face answers to, longest first."""
    return population.face_names(REPO / "refdata")


def face_pattern() -> "re.Pattern[str]":
    body = "|".join(re.escape(name) for name in face_names())
    # the alternation MUST be grouped: without ``(?:...)`` the alternation
    # binds looser than the lookarounds, so only the first alternative gets
    # the lookbehind and only the last gets the lookahead, and every name in
    # between matches as a bare substring ("adversarial", "Interior").
    return re.compile(rf"(?<![A-Za-z0-9])(?:{body})(?![A-Za-z0-9_])")


def scan(paths, pattern) -> dict[str, int]:
    """``{path relative to the repo: how many face names it holds}``."""
    hits: dict[str, int] = {}
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        found = pattern.findall(text)
        if found:
            hits[str(path.relative_to(REPO))] = len(found)
    return hits


def tree_files() -> list[Path]:
    """Every file git would publish: tracked, or untracked and not ignored.

    One ``git ls-files`` call rather than a walk with a hand-kept skip list,
    so a new ignore rule cannot leave a stale exception behind here, and a
    file written but not yet added is held to the rule before it is
    committed rather than after.
    """
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=REPO, capture_output=True, text=True, check=True).stdout
    return [REPO / rel for rel in sorted(set(out.split("\0")))
            if rel and (REPO / rel).is_file()]


def source_files() -> list[Path]:
    """The retired-vocabulary roots: the six code roots and ``docs/*.md``."""
    found = []
    for path in tree_files():
        rel = path.relative_to(REPO)
        if path.suffix in _BINARY:
            continue
        if rel.parts[0] in ROOTS or (rel.parts[0] == "docs"
                                     and len(rel.parts) == 2
                                     and path.suffix == ".md"):
            found.append(path)
    return found


# ---------------------------------------------------------------------------
# the rule
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not MANIFEST.is_file(), reason="no population manifest")
def test_no_file_outside_the_manifest_names_a_face():
    """Zero face names in every file git would publish, bar the manifest."""
    hits = {path: count
            for path, count in scan(tree_files(), face_pattern()).items()
            if path != MANIFEST_REL}
    assert not hits, (
        f"{len(hits)} file(s) name a reference face outside "
        f"{MANIFEST_REL}. Refer to the ROLE the selection rule gives a face "
        f"(grotesque-representative, the drop-in group, ...), resolved "
        f"through phene_type.evaluate.subsets at run time; a tracked artifact "
        f"that must point at one face writes its neutral id "
        f"(phene_type.model.population.face_ids). Offenders: "
        f"{sorted(hits.items())}")


@pytest.mark.skipif(not MANIFEST.is_file(), reason="no population manifest")
def test_the_alphabet_holds_every_spelling_the_manifest_gives():
    """The gate reads a face's key, family, alias and file name alike.

    A gate whose alphabet is narrower than the manifest's spellings would
    pass a file that names a face by its filename or by the name a family
    carries in parentheses -- exactly the spellings an ignore rule, a CI
    script or a provenance note reaches for.
    """
    from phene_type.fonts import load_manifest

    names = set(face_names())
    missed = []
    for entry in load_manifest(MANIFEST).entries:
        spellings = {entry.key, entry.family, Path(entry.path).name,
                     Path(entry.path).stem}
        spellings |= set(re.findall(r"\(([^)]*)\)", entry.family))
        missed += sorted(s for s in spellings - names - COLLISIONS)
    assert not missed, f"spellings the gate does not read: {missed}"


def test_every_face_has_a_neutral_id():
    """The ids a tracked artifact writes are the manifest's, one per face."""
    ids = population.face_ids(REPO / "refdata")
    assert ids, "no manifest"
    assert len(set(ids.values())) == len(ids)
    assert all(re.fullmatch(r"face-[0-9]{2,}", i) for i in ids.values())
    # an id is never itself a spelling of a face
    assert not set(ids.values()) & set(face_names())


# ---------------------------------------------------------------------------
# the words
# ---------------------------------------------------------------------------

#: The retired vocabulary.  "Primary" was the word that gave three faces a
#: standing no rule had given them; with the standing
#: gone the word has nothing left to mean, and the plain descriptions —
#: "the replication set", "the fit set", "the population" — say what is
#: actually meant and stay true when the rule lands somewhere else.
#: ``observations/observed.yaml`` is NOT scanned: a row's ``record:`` is a
#: ledger value.  The shipped genomes are generated, and a generated file's
#: comments are the generator's.
RETIRED_PHRASES = re.compile(
    r"primary reference|primary sample|primary trio|three primary")


@pytest.mark.release
def test_the_phrase_primary_reference_does_not_recur():
    """"Primary reference" is out of the vocabulary."""
    hits = scan(source_files(), RETIRED_PHRASES)
    hits.pop(str(Path("tests") / "test_face_names.py"), None)
    assert not hits, f"the retired phrase recurs: {sorted(hits.items())}"
