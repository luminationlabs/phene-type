"""Documentation-status gates.

A documentation status sweep found the same *classes* of drift in several
places at once: a count restated in prose after the tree
moved, a path left behind by a relocation, an index that stopped listing
everything it indexes, a reading path that named a document that no longer
existed.  A class that recurs is a class worth gating, so each one is pinned
here — the next drift fails a test instead of waiting for a reader to be
misled by it.

Two rules this file is written to respect:

* **History is never checked against today.**  A batch record, a review
  package, an adversarial review and a migration ledger are *true on their
  date* and their numbers are their era's numbers.  Only the NORMATIVE tier
  is gated; everything in `docs/research/` except the two language documents
  is deliberately outside it, and the two dated review packages are no longer
  in the tree at all (archived under `history/`).
* **A gate that needs an exception states the exception by name**, with the
  reason, in the table beside it — never by weakening the rule.

Precedent: ``tests/test_api.py::test_the_docs_list_the_same_surface``.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from phene_type import api

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
RESEARCH = DOCS / "research"

#: The reading path of `docs/STATUS.md` §"Normative sources, in the order a
#: cold reader should take them".  These are the documents a third party
#: builds a new glyph or a new renderer from, and the only ones gated here.
#: `MILESTONES.md` and the two language documents are archived, the language
#: documents having been merged into `DESCRIPTION-SPEC.md`.
READING_PATH = (
    "README.md",
    "docs/API.md",
    "docs/ARCHITECTURE.md",
    "docs/BOUNDARIES.md",
    "docs/DESCRIPTION-SPEC.md",
    "docs/RENDERERS.md",
    "docs/TEST-PLAN.md",
    "docs/STATUS.md",
)

NORMATIVE = tuple(ROOT / rel for rel in READING_PATH) + (
    ROOT / "observations" / "README.md",
    RESEARCH / "README.md",
)

#: Directories whose contents are generated, vendored or virtual, and so are
#: not evidence that a cited path exists.  ``build`` is skipped only at the
#: TOP level: ``src/phene_type/build/`` is the compile stage, four source files, and
#: an unanchored rule here would repeat a known ``.gitignore`` defect.
#: ``worktrees`` is here for the same reason as ``.venv``: a git worktree kept
#: inside the checkout is a copy of another revision, not evidence that this
#: revision has a file — a document citing a path that was renamed here would
#: be passed by the pre-rename copy sitting in a worktree.
_SKIP_DIRS = {".git", ".venv", "worktrees", "dist", ".pytest_cache",
              "__pycache__", "phene_type.egg-info", "node_modules",
              ".mypy_cache"}
#: ``history`` is here for the same reason ``worktrees`` is:
#: `history/docs/research/` holds the archived records.  It is gitignored
#: and LOCAL -- the machine that ran the sweep has it and a clone
#: does not -- so a file inside it is not evidence that this revision carries
#: the document a citation names.  Without this entry every archived citation
#: would resolve here and fail for the reader the gate exists for.
_SKIP_TOP = {"build", "dist", "history"}

#: Font binaries are licence-gated and none is committed: the population's
#: drop-in faces are measure-only and the fetched ones are retrieved locally
#: (`refdata/LICENSE-NOTES.md`).  A clean clone has none of them, so their
#: presence on disk is not evidence either way and a document may cite one at
#: any time.  Matched by EXTENSION rather than by name, because no test may
#: spell a population face.
_LICENCE_GATED = re.compile(r"\.(?:ttf|ttc|otf|woff2?)$")

#: A backticked token that looks like a repository path.
_PATH_TOKEN = re.compile(
    r"`([A-Za-z0-9_][A-Za-z0-9_./-]*"
    r"\.(?:md|py|yaml|yml|toml|json|otf|ttf|ttc|cfg|ini|txt|sh|fea))`")

#: A path lands here only because the document is *right* to name it.
ALLOWED_ABSENT: dict[tuple[str, str], str] = {

    # --- named BECAUSE they do not exist: the documents' own correction
    # notes say which planned file was never written, rather than deleting
    # the sentence that assumed it.  A path here is a path the document is
    # RIGHT to name.
    ("docs/ARCHITECTURE.md", "model/rendered.py"):
        "§3's regeneration note: named as never written (it is render/base.py)",
    ("docs/ARCHITECTURE.md", "evaluate/refs.py"):
        "§3's regeneration note: named as never written",
    ("docs/ARCHITECTURE.md", "genomes/humanist-sketch.yaml"):
        "§3's regeneration note: named as never written (shipped as humanist)",
    ("docs/TEST-PLAN.md", "humanist-sketch.yaml"):
        "§f1's path correction: named as the pre-2026-09-03 name",
    ("docs/TEST-PLAN.md", "tests/test_determinism.py"):
        "§h's rebuild: named as never written (determinism is in "
        "tests/test_build.py)",
    ("docs/TEST-PLAN.md", "tests/test_reconstruction.py"):
        "§h's rebuild: named as never written (the exam was "
        "tools/fit_reference.py, itself retired 2026-09-08)",

    # --- `reference-fit` and the tool built for it were retired rather than
    # renamed, so these paths are gone for good; the citing documents name
    # them as dated history, and this project does not rewrite that history.
    ("docs/TEST-PLAN.md", "genomes/shipped/reference-fit.yaml"):
        "the 2026-09-08 retirement note itself, naming the file that no "
        "longer exists",
    ("docs/TEST-PLAN.md", "tools/fit_reference.py"):
        "the 2026-09-08 retirement note and the §h inventory row, both "
        "naming the tool that no longer exists",
}


def _repo_files() -> set[str]:
    out = set()
    for path in ROOT.rglob("*"):
        parts = path.relative_to(ROOT).parts
        if parts[0] in _SKIP_TOP or any(part in _SKIP_DIRS for part in parts):
            continue
        if path.is_file():
            out.add(path.relative_to(ROOT).as_posix())
    return out


_FILES = _repo_files()


def _resolves(token: str) -> bool:
    """A cited path resolves if any tracked file ends with it.

    The documents legitimately abbreviate — `identity.yaml` for
    `corpus/identity.yaml`, `render/grotesque.py` for the module
    under `src/phene_type/` — so a suffix match is the honest rule.  What it still
    catches is a path that names nothing at all: a moved file, a renamed
    module, a test that no longer exists.
    """
    token = token.lstrip("./")
    if _LICENCE_GATED.search(token):
        return True
    return any(f == token or f.endswith("/" + token) for f in _FILES)


#: The archive rule, shared with `tools/check_doc_links.py` so that the list of
#: archived records lives in exactly one place.  A normative document may cite
#: an archived record -- history is never deleted
#: and a dated sentence still names what it named -- but only where the
#: citation SAYS it is archived, within `_ARCHIVE_WINDOW` lines.  The precedent
#: is `test_the_normative_docs_point_at_the_ledger_where_it_actually_lives`,
#: which admits the pre-extraction ledger path on the same terms.
sys.path.insert(0, str(ROOT / "tools"))
import check_doc_links as _links  # noqa: E402

#: A release check, not a per-change one: this file reads the docs, the
#: provenance record or the runner's own identity, none of which a change to
#: a letter or a renderer can move.  `-m release` runs it.
pytestmark = pytest.mark.release

_ARCHIVE_WINDOW = 2


def _archived_and_marked(doc: Path, token: str) -> bool:
    """True where the document names an archived record AND says so."""
    if token.rsplit("/", 1)[-1] not in _links.ARCHIVED:
        return False
    lines = doc.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        if token not in line:
            continue
        window = "\n".join(lines[max(0, i - _ARCHIVE_WINDOW):
                                 i + _ARCHIVE_WINDOW + 1]).lower()
        if "archiv" not in window:
            return False
    return True


def _cited_paths(doc: Path):
    rel = doc.relative_to(ROOT).as_posix()
    for lineno, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
        for match in _PATH_TOKEN.finditer(line):
            yield rel, lineno, match.group(1)


# ---------------------------------------------------------------------------
# 1. Paths
# ---------------------------------------------------------------------------

def test_every_repo_path_the_normative_docs_cite_exists():
    """A dead path in a normative document is a dead end for the reader.

    The release gate is *a third party can build a new glyph or a new
    renderer from the documentation alone*; a reader sent to a file that is
    not there cannot.
    """
    dead = []
    for doc in NORMATIVE:
        for rel, lineno, token in _cited_paths(doc):
            if _resolves(token):
                continue
            if (rel, token) in ALLOWED_ABSENT:
                continue
            if _archived_and_marked(doc, token):
                continue
            dead.append(f"{rel}:{lineno} cites `{token}`, which is not in the tree")
    assert not dead, "dead paths in the normative documentation:\n" + "\n".join(dead)


def test_the_allowed_absent_table_has_no_dead_entries():
    """An exception that stopped being needed is itself drift."""
    stale = []
    for (rel, token), reason in ALLOWED_ABSENT.items():
        doc = ROOT / rel
        assert doc.is_file(), f"{rel} in ALLOWED_ABSENT does not exist"
        if _resolves(token):
            stale.append(f"{rel}: `{token}` now exists — drop the exception "
                         f"({reason})")
            continue
        if not any(t == token for _, _, t in _cited_paths(doc)):
            stale.append(f"{rel}: no longer cites `{token}` — drop the exception")
    assert not stale, "\n".join(stale)


def test_the_normative_docs_point_at_the_ledger_where_it_actually_lives():
    """`observations/observed.yaml`, not `corpus/observed.yaml`.

    The ledger was once a corpus file; `docs/BOUNDARIES.md` §2.3 moved it
    out.  The old path may still be *named* — history is never deleted —
    but only where the new one is named beside it, so a reader is never sent
    to the wrong file.  The exceptions are in ALLOWED_ABSENT with reasons.
    """
    from phene_type.schema.loader import ledger_path

    assert ledger_path().resolve() == (ROOT / "observations" / "observed.yaml"), \
        "the ledger moved again; this whole test needs rewriting, not relaxing"

    unmarked = []
    for doc in NORMATIVE:
        rel = doc.relative_to(ROOT).as_posix()
        if (rel, "corpus/observed.yaml") in ALLOWED_ABSENT:
            continue
        lines = doc.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if "corpus/observed.yaml" not in line:
                continue
            window = "\n".join(lines[max(0, i - 3):i + 8])
            if "observations/observed.yaml" not in window:
                unmarked.append(f"{rel}:{i + 1} names the pre-extraction ledger "
                                f"path with no pointer to observations/observed.yaml")
    assert not unmarked, "\n".join(unmarked)


# ---------------------------------------------------------------------------
# 2. The one count stated in prose
# ---------------------------------------------------------------------------

def test_the_readme_states_the_shipped_corpus_size():
    """The README's opening states the corpus size: **101**, never 62, 64 or 65.

    The only prose count still gated.  The rest -- the size of the public
    surface, the ledger census, the suite's wall times -- were pins on numbers
    that move for good reasons, and a pin that fires on good news trains a
    reader to edit the test.
    """
    corpus = api.load_corpus()
    characters = len(corpus.characters)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    lede = readme[:readme.index("## Install")] if "## Install" in readme else readme
    assert f"{characters} characters" in lede, \
        f"README.md's opening does not state the corpus size ({characters})"
    for stale in (62, 64, 65):
        assert f"{stale} letters" not in lede and f"{stale} characters" not in lede \
            and f"{stale} glyphs" not in lede, \
            f"README.md's opening states a pre-punctuation size ({stale})"


# ---------------------------------------------------------------------------
# 3. The maps: the reading path and the research index
# ---------------------------------------------------------------------------

def test_every_document_on_the_reading_path_exists():
    """READING_PATH is the route the release gate's reader takes."""
    missing = [p for p in READING_PATH if not (ROOT / p).is_file()]
    assert not missing, f"the reading path names documents that do not exist: {missing}"


def test_the_reading_path_names_no_archived_document():
    """A route that steps through a file a clone does not have is not a route."""
    gone = [p for p in READING_PATH
            if p.rsplit("/", 1)[-1] in _links.ARCHIVED
            or p in ("docs/MILESTONES.md", "docs/research/LANGUAGE-V2.md",
                     "docs/research/LANGUAGE-V21.md")]
    assert not gone, f"the reading path names archived documents: {gone}"


def test_the_research_index_lists_every_research_document():
    """`docs/research/README.md` is the cold reader's map of that directory.

    Two documents remain there and neither binds; a third that appears without
    a row is a document the reader will not know whether to trust.
    """
    index = RESEARCH / "README.md"
    text = index.read_text(encoding="utf-8")
    documents = sorted(p.name for p in RESEARCH.glob("*.md") if p != index)
    assert documents == ["EVALUATION-POPULATION.md", "STYLE-SPACE.md"], \
        f"docs/research/ holds {documents}; the index and this test expect two"
    missing = [name for name in documents if name not in text]
    assert not missing, f"docs/research/README.md does not list {missing}"


def test_no_research_document_is_normative():
    """The language is `docs/DESCRIPTION-SPEC.md` now, and it is not in there."""
    text = (RESEARCH / "README.md").read_text(encoding="utf-8")
    assert "normative" in text.lower(), \
        "the research index must say what these documents are not"
    assert "DESCRIPTION-SPEC.md" in text, \
        "the research index must point at the normative language reference"


# ---------------------------------------------------------------------------
# 5. No machine path anywhere in the tree
# ---------------------------------------------------------------------------

#: The prefixes an absolute path on a developer's machine starts with.  A
#: provenance record says *which* file was read, never *where on whose disk*:
#: a repo-relative path under `refdata/` is the same provenance as an absolute
#: one without the identifying detail.
#: Assembled from pieces so that this file does not match its own rule.
_MACHINE_PATH = re.compile(
    r"(?<![\w.])(" + "|".join("/" + p + "/" for p in ("Users", "home", "private"))
    + r"|[A-Z]:\\[A-Za-z])")   # a Windows drive path, not a YAML "a:\n" literal


def test_no_tracked_file_carries_a_machine_path():
    """Project rule: no absolute paths in the repository.

    Every tracked text file is read; binaries and the virtualenv are not
    tracked.  The one legitimate absolute path -- a URL -- does not start
    with a machine prefix, so it is not caught.
    """
    import subprocess

    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, check=True,
                             capture_output=True, text=True).stdout.split()
    hits = []
    for rel in tracked:
        path = ROOT / rel
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if _MACHINE_PATH.search(line):
                hits.append(f"{rel}:{lineno}: {line.strip()[:100]}")
    assert not hits, "absolute machine paths in tracked files:\n" + "\n".join(hits)
