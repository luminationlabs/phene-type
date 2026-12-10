"""Counts stated in prose, held to the tree that produces them.

A count written into a document goes stale the day the tree moves.  The
generated tables (`docs/STATUS.md`, the README's numbers) are rewritten by
their tools and compared in the release suite; this file holds the few counts
that are still prose, and are cheap to read, in the fast suite, so the drift
fails the change that causes it.  Each test reads the number from the code
that owns it, never from a literal here.
"""

from __future__ import annotations

import re
from pathlib import Path

from phene_type import api
from phene_type.schema.ledger_check import ledger_census

ROOT = Path(__file__).resolve().parents[1]
WORDS = {2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven",
         8: "Eight", 9: "Nine", 10: "Ten"}


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_the_licences_state_the_corpus_size_and_name_real_files():
    """The corpus licence's scope and the path map count the descriptions the
    corpus holds, and every corpus file they name exists."""
    characters = len(api.load_corpus().characters)
    corpus = ROOT / "corpus"
    for rel in ("LICENSING.md", "LICENSE-CORPUS"):
        text = _read(rel)
        assert f"{characters} character descriptions" in text, rel
        scope = text[text.index("corpus/"):][:400]
        for name in re.findall(r"([a-z-]+\.yaml)", scope):
            assert (corpus / name).is_file(), (rel, name)


def test_the_readme_counts_the_shipped_genomes():
    """The README's status paragraph says how many genomes ship."""
    shipped = api.shipped_genomes()
    readme = _read("README.md")
    lede = readme[:readme.index("## Install")]
    assert f"{WORDS[len(shipped)]} genomes ship" in lede
    for name in shipped:
        assert f"`{name}`" in lede, name


def test_no_prose_states_a_stale_ledger_census():
    """Where the CI workflow, the plan or the README state the ledger's row or
    unmeasured count, it is the count `phene-type ledger --gate` reads."""
    corpus = api.load_corpus()
    census = ledger_census(corpus.observations, corpus)
    for rel in (".github/workflows/ci.yml", "docs/PLAN.md", "README.md"):
        text = _read(rel)
        for found in re.findall(r"(\d+) unmeasured", text):
            assert int(found) == census["unmeasured"], (rel, found)
        for found in re.findall(r"ledger\W[^.\n]{0,30}?(\d+) rows", text):
            assert int(found) == census["rows"], (rel, found)
