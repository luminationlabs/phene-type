"""Shared fixtures: population faces resolved by ROLE, skipped when absent.

A test never names a face.  A test that needs a real font asks the selection
rule for a ROLE and takes whatever face the rule lands on,
so the suite says what it needs rather than which files somebody happened to
have.

Two sets are offered here, and they are different things:

**The replication set** — :func:`phene_type.evaluate.subsets.reference_roles`
run over the population, one medoid per style class.  This is what a test
means when it needs "a real professional face", or four of them spanning the
population's classes.  It is recomputed from the population every time, so
a test written against it stays true when the rule lands somewhere else.

**The v1 fit set** — the three faces the earliest measurements were taken on,
identified by the manifest's own record of them (its ``batch 0`` entries, the
seed population that predates the wide fetch) and never by name.  Only tests
that reproduce a historical number use it, and they say so.

Nothing here is an authority on disk.  When the population is not on this
machine the fixtures resolve to nothing and the markers skip, naming the tool
that regenerates the input — ``tools/fetch_fonts.py`` and
``tools/style_space.py`` — rather than a face.
"""

from __future__ import annotations

import os
import zlib
from functools import lru_cache
from pathlib import Path

import pytest

from phene_type.evaluate import subsets
from phene_type.evaluate.raster import ReferenceFont, load_font
from phene_type.model.population import manifest

REFDATA = Path(__file__).resolve().parents[1] / "refdata"

#: BOUNDARIES §3 / `.gitignore`: the PER-FACE raw reference measurement
#: tables under `refdata/wide/` are not version-controlled -- they carry
#: per-font-per-feature values and are regenerable by fetch + probe.  A
#: clean clone therefore does not have them, and the handful of tests that read
#: one skip instead of erroring, exactly as the font-dependent tests below do.
#: In a working tree that has run the probes, nothing skips.
WIDE = REFDATA / "wide"

#: Every way "the population is not on this machine" can present itself: no
#: style-space embedding, a candidate whose file is missing, no manifest at
#: all.  A test that needs a face treats all of them as a skip.
_ABSENT = (subsets.MissingEmbedding, subsets.MissingFaces, FileNotFoundError,
           KeyError)

#: What a clean clone runs to get the input back.  It names TOOLS, because the
#: manifest is the only tracked file that names faces.
REGENERATE = (
    "fetch the population with tools/fetch_fonts.py "
    "(and drop in the manifest's drop-in faces, see refdata/LICENSE-NOTES.md), "
    "then build the style-space embedding with tools/style_space.py")


def genome_path(name: str) -> Path:
    """A genome's file, by name, wherever the tree keeps it
    (``loader.genome_file``: shipped first, then the drafts').  A test that
    reads a particular genome asks for it by name, so it reads the same file
    before and after the genome moves from one directory to the other."""
    from phene_type.schema import loader

    return loader.genome_file(name)


def every_genome() -> tuple[str, ...]:
    """The name of every genome the tree draws, shipped or draft, sorted."""
    from phene_type.schema import loader

    return tuple(sorted({path.stem for root in (loader.genome_root(),
                                                loader.preview_root())
                         for path in root.glob("*.yaml")}))


#: CI runs the fast suite as several jobs side by side.  Each job sets this
#: to ``k/n`` and runs the k-th of n parts; unset, every test runs.
PART_VARIABLE = "PHENE_TEST_PART"


def in_part(nodeid: str, part: str) -> bool:
    """Whether a test belongs to ``part``, written ``k/n`` with 1 <= k <= n.

    A test's part is a checksum of its id, so the n parts are disjoint and
    together hold every test, whatever order the tests are collected in.
    """
    index, _, count = part.partition("/")
    k, n = int(index), int(count)
    if not 1 <= k <= n:
        raise ValueError(f"{PART_VARIABLE}={part!r}: expected k/n, 1 <= k <= n")
    return zlib.crc32(nodeid.encode("utf-8")) % n == k - 1


def pytest_collection_modifyitems(config, items):
    part = os.environ.get(PART_VARIABLE)
    if not part:
        return
    kept = [item for item in items if in_part(item.nodeid, part)]
    dropped = [item for item in items if not in_part(item.nodeid, part)]
    config.hook.pytest_deselected(items=dropped)
    items[:] = kept


def requires_wide_artifact(name: str, regenerated_by: str):
    """Skip when the un-tracked per-face artifact *name* is absent."""
    return pytest.mark.skipif(
        not (WIDE / name).is_file(),
        reason=(f"refdata/wide/{name} not present (per-face raw artifact, not "
                f"version-controlled -- regenerate with {regenerated_by})"),
    )


# ---------------------------------------------------------------------------
# the replication set: roles, resolved by the rule
# ---------------------------------------------------------------------------

@lru_cache(maxsize=8)
def reference_roles(subset: str = subsets.REPLICATION_SUBSET
                    ) -> tuple[tuple[str, Path, str, str | None], ...]:
    """``((role, path, style class, sub-family), ...)`` for a subset.

    Empty -- never an exception -- when the population, the embedding or a
    candidate's file is not on this machine, so a module-level ``skipif`` can
    ask this at collection time on a clone with no fonts.
    """
    try:
        return tuple(subsets.reference_roles(subset, REFDATA))
    except _ABSENT:                                    # pragma: no cover
        return ()


def _load(path: Path, label: str, family: str | None) -> ReferenceFont:
    options = {"family": family, "subfamily": "Regular"} if family else {}
    return load_font(path, label=label, **options)


# ---------------------------------------------------------------------------
# the v1 fit set: the manifest's own record of the seed population
# ---------------------------------------------------------------------------

def _v1_keys() -> list[str]:
    """The manifest keys of the v1 fit set, present on this machine or not."""
    return sorted(key for key, entry in manifest(REFDATA).items()
                  if entry.get("batch") == 0)


@lru_cache(maxsize=1)
def v1_fit_set() -> tuple[tuple[str, Path, str | None], ...]:
    """``((label, path, sub-family), ...)`` for the historical v1 fit set.

    The faces TEST-PLAN §0 and the earliest measurements were taken on,
    before the population was widened.  They are identified structurally --
    the manifest's ``batch 0`` entries, in manifest-key order -- and labelled
    ``v1-fit-1``..``v1-fit-3``, so a test can reproduce a historical number
    without spelling the face it was read on.  A member whose file is not on
    this machine is dropped, which is what a clone without the drop-in faces
    gets.
    """
    out: list[tuple[str, Path, str | None]] = []
    for key, entry in sorted(manifest(REFDATA).items()):
        if entry.get("batch") != 0:
            continue
        if entry.get("drop_in_file"):
            path = REFDATA / str(entry["drop_in_file"])
            family = entry.get("drop_in_family") or None
        elif entry.get("file"):
            path = WIDE / str(entry["file"])
            family = None
        else:                                          # pragma: no cover
            continue
        if path.exists():
            out.append((f"v1-fit-{len(out) + 1}", path, family))
    return tuple(out)


@lru_cache(maxsize=1)
def collection_faces() -> tuple[tuple[Path, str], ...]:
    """``((path, sub-family), ...)`` for every face read out of a COLLECTION.

    A face the manifest gives a sub-family for is one whose file holds more
    than one face, so opening it is a selection problem rather than a load.
    That is a property of the file, not of the design, which is why the one
    test that exercises collection handling can ask for it by this rule.
    """
    out: list[tuple[Path, str]] = []
    for _key, entry in sorted(manifest(REFDATA).items()):
        family = entry.get("drop_in_family")
        if not family:
            continue
        path = REFDATA / str(entry["drop_in_file"])
        if path.exists():
            out.append((path, str(family)))
    return tuple(out)


# ---------------------------------------------------------------------------
# markers
# ---------------------------------------------------------------------------

#: The rule can resolve the replication set here: the population's fonts and
#: the style-space embedding are both present.
requires_replication_set = pytest.mark.skipif(
    not reference_roles(),
    reason=f"no replication set on this machine -- {REGENERATE}")

#: Every member of the v1 fit set is present.  Only a test reproducing a
#: dated historical measurement needs this; everything else wants the rule's
#: answer above.
requires_v1_fit_set = pytest.mark.skipif(
    not _v1_keys() or len(v1_fit_set()) < len(_v1_keys()),
    reason=("the v1 fit set is not complete on this machine -- drop the "
            "manifest's drop-in faces in (refdata/LICENSE-NOTES.md)"))

#: A face whose file is a collection is present.
requires_collection_face = pytest.mark.skipif(
    not collection_faces(),
    reason=("no collection face on this machine -- drop the manifest's "
            "drop-in faces in (refdata/LICENSE-NOTES.md)"))

#: TEST-PLAN §0: the v1 fit set's faces are measure-only and may be absent.
#: This name is kept because ``tests/test_punctuation.py`` imports it; it
#: means "the whole v1 fit set is here", which is what that file's one user
#: of it requires.
requires_proprietary_refs = requires_v1_fit_set


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def replication_fonts() -> list[tuple[str, ReferenceFont]]:
    """``[(role, font)]`` -- the replication set, opened, in role order."""
    return [(role, _load(path, role, family))
            for role, path, _klass, family in reference_roles()]


@pytest.fixture(scope="session")
def a_reference_face(replication_fonts) -> ReferenceFont:
    """One real professional face: the first role the rule returns.

    Which one is the rule's business.  Every test using this fixture is
    asking for "a font that a designer drew", not for a particular design.
    """
    if not replication_fonts:                          # pragma: no cover
        pytest.skip(f"no replication set on this machine -- {REGENERATE}")
    return replication_fonts[0][1]


@pytest.fixture(scope="session")
def a_reference_path() -> Path:
    """A replication-set face as a bare FILE, for tools that take a path.

    The first role whose file holds one face and needs no sub-family
    selection, because a caller that only takes a path cannot express one.
    """
    for _role, path, _klass, family in reference_roles():
        if not family:
            return path
    pytest.skip(                                       # pragma: no cover
        f"no single-face replication-set file on this machine -- {REGENERATE}")


@pytest.fixture(scope="session")
def v1_fit_fonts() -> list[tuple[str, ReferenceFont]]:
    """``[(label, font)]`` -- the v1 fit set, opened, in manifest-key order."""
    return [(label, _load(path, label, family))
            for label, path, family in v1_fit_set()]


@pytest.fixture(scope="session")
def collection_face() -> ReferenceFont:
    """The first face the manifest reads out of a font COLLECTION."""
    faces = collection_faces()
    if not faces:                                      # pragma: no cover
        pytest.skip("no collection face on this machine")
    path, family = faces[0]
    return _load(path, "collection-face", family)
