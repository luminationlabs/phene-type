"""The link check, run in the suite.

Archiving sweeps moved superseded records out of the tree and into `history/`,
which is **gitignored**: the machine that did the sweep still has them and a
clone does not. A kept document that links one of them without saying it is
archived sends its reader to a file the reader cannot open — a class of drift
that can recur, so it is gated rather than re-found
(`tests/test_doc_status.py`'s opening note).

The rule lives in `tools/check_doc_links.py`, so that a person can run it
directly; this file is what makes the suite fail when it is broken.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import check_doc_links as checker  # noqa: E402

import pytest

#: A release check, not a per-change one: this file reads the docs, the
#: provenance record or the runner's own identity, none of which a change to
#: a letter or a renderer can move.  `-m release` runs it.
pytestmark = pytest.mark.release


def test_no_kept_document_links_to_a_missing_file():
    """Every `.md` link resolves, or says it is archived, or is excepted."""
    findings = checker.check()
    assert not findings, (
        "kept documents link to files that are not in the tree:\n"
        + "\n".join(findings))


def test_the_allowed_absent_table_has_no_dead_entries():
    """An exception that stopped being needed is itself drift."""
    tracked = set(checker._tracked())
    stale = []
    for (rel, token), reason in checker.ALLOWED_ABSENT.items():
        assert (ROOT / rel).is_file(), f"{rel} in ALLOWED_ABSENT does not exist"
        if checker._resolves(token, tracked):
            stale.append(f"{rel}: `{token}` now exists — drop the exception "
                         f"({reason})")
        elif token not in (ROOT / rel).read_text(encoding="utf-8"):
            stale.append(f"{rel}: no longer names `{token}` — drop the exception")
    assert not stale, "\n".join(stale)


def test_the_archive_lists_are_disjoint_and_exhaustive():
    """Each batch keeps its own list; ARCHIVED is exactly their union.

    The record that used to be read back here is itself archived now, so the
    cross-check is between the lists rather than against a document a clone
    does not have.
    """
    batches = (checker.ARCHIVED_H2, checker.ARCHIVED_H3, checker.ARCHIVED_H6,
               checker.ARCHIVED_P3)
    union = set()
    for names in batches:
        clash = union & set(names)
        assert not clash, f"a record is listed in two archive batches: {sorted(clash)}"
        union |= set(names)
    assert checker.ARCHIVED == union, \
        "ARCHIVED must be exactly the union of the per-batch lists"


def test_the_phase_three_archive_is_on_the_disk_archive():
    """Every record in ``ARCHIVED_P3`` left the tree and is under `history/`.

    `history/` is gitignored, so this asserts only on the machine that ran the
    sweep; a clone skips it rather than failing for not having what it is not
    meant to have.
    """
    archive = ROOT / "history" / "docs"
    if not archive.is_dir():
        pytest.skip("history/ is local to the machine that ran the archive sweep")
    found = {p.name for p in archive.rglob("*.md")}
    missing = sorted(n for n in checker.ARCHIVED_P3 if n not in found)
    assert not missing, f"archived but not under history/docs/: {missing}"


def test_the_archived_records_are_not_in_the_tracked_tree():
    """The point of the move: a clone has none of them.

    Each list is checked against the directory its records lived in:
    ``ARCHIVED_H2`` against ``docs/research/``, ``ARCHIVED_H3`` against the
    ``docs/`` top level, ``ARCHIVED_H6`` against ``refdata/metrics/``.
    """
    tracked = set(checker._tracked())
    still = sorted(
        [n for n in checker.ARCHIVED_H2
         if checker._resolves("docs/research/" + n, tracked)]
        + [n for n in checker.ARCHIVED_H3
           if checker._resolves("docs/" + n, tracked)]
        + [n for n in checker.ARCHIVED_H6
           if checker._resolves("refdata/metrics/" + n, tracked)]
        + [n for n in checker.ARCHIVED_P3
           if checker._resolves("docs/" + n, tracked)
           or checker._resolves("docs/research/" + n, tracked)])
    assert not still, (
        f"these records are listed as archived but are still tracked: {still}")


def test_the_tool_runs_as_a_command():
    """A person can run it directly, which is why it is a tool and not a test."""
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "check_doc_links.py")],
        cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "doc links:" in proc.stdout
