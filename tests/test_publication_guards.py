"""The publication guards, which must run on every change, not only before a
release.

``test_not_one_font_binary_is_version_controlled``
    BOUNDARIES §3 and the ``.gitignore``'s first rule, made a gate.  A font
    binary that reaches the index is a licence breach the moment it is pushed,
    so this cannot wait for ``-m release``.

``test_no_document_quotes_a_person`` and ``test_no_document_calls_a_person_verbatim``
    AGENTS.md's rule that no tracked file records what a person said: a
    decision is written as a rule, with its date and its numbers.  The two
    shapes that material has taken in this repository are caught in the
    documentation a reader is sent to: a double-quoted string in the same
    sentence as the word "owner", and the word "verbatim" introducing
    someone's words.

Its companion, the face-name rule -- no file outside ``refdata/fonts.yaml``
names a reference face -- is ``tests/test_face_names.py``, and runs on every
change too: a name lands in a comment as easily as in a value.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]


def test_not_one_font_binary_is_version_controlled():
    """BOUNDARIES §3 and the .gitignore's first rule, made a gate."""
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, check=True,
                             capture_output=True, text=True).stdout.split()
    fonts_tracked = [p for p in tracked
                     if p.lower().endswith((".ttf", ".otf", ".ttc", ".woff",
                                            ".woff2"))]
    assert not fonts_tracked, (
        "font binaries are tracked: " + ", ".join(fonts_tracked))


#: The top-level documents the person-quote guards read, beside `docs/**/*.md`.
DOC_TOP = ("README.md", "AGENTS.md", "CONTRIBUTING.md", "CHANGELOG.md")

#: A sentence ends at . ! or ? before white space, at a blank line, and where
#: a line starts a table row, a list item, a heading or a quoted block.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n\s*\n|\n(?=\s*(?:\||[-*+] |\d+\. |#|>))")
_QUOTE = re.compile("[\"“”]")
_OWNER = re.compile(r"\bowner\b", re.IGNORECASE)
_VERBATIM = re.compile(r"\bverbatim\b", re.IGNORECASE)
#: Words that make "verbatim" about a person's words rather than about a copy
#: of a file, a table or a section.
_PERSONAL = re.compile(r"\b(owner|direction|said|says|asked|wrote|words|"
                       r"remark|instruction|review|comment)\b", re.IGNORECASE)

#: Sentences the quote guard passes, as ``(path, text the sentence contains)``
#: with the reason.  Empty: no tracked document needs one.
QUOTE_ALLOWED: dict[tuple[str, str], str] = {}


def documents(root: Path = ROOT) -> list[str]:
    """The tracked documentation, as paths relative to ``root``."""
    tracked = subprocess.run(["git", "ls-files"], cwd=root, check=True,
                             capture_output=True, text=True).stdout.split()
    return [p for p in tracked
            if p in DOC_TOP or (p.startswith("docs/") and p.endswith(".md"))]


def _sentences(root: Path, paths: Iterable[str]):
    for rel in paths:
        text = (root / rel).read_text(encoding="utf-8")
        for sentence in _SENTENCE_END.split(text):
            if sentence.strip():
                yield rel, " ".join(sentence.split())


def owner_quotes(root: Path = ROOT, paths: Iterable[str] | None = None) -> list[str]:
    """Every sentence that sets a double-quoted string beside the word
    "owner", as ``path: sentence``."""
    return [f"{rel}: {s[:160]}"
            for rel, s in _sentences(root, documents(root) if paths is None else paths)
            if _OWNER.search(s) and _QUOTE.search(s)
            and not any(rel == f and key in s for f, key in QUOTE_ALLOWED)]


def verbatim_words(root: Path = ROOT, paths: Iterable[str] | None = None) -> list[str]:
    """Every sentence that calls a person's words "verbatim"."""
    return [f"{rel}: {s[:160]}"
            for rel, s in _sentences(root, documents(root) if paths is None else paths)
            if _VERBATIM.search(s) and (_QUOTE.search(s) or _PERSONAL.search(s))]


def test_no_document_quotes_a_person():
    """AGENTS.md: a decision is a rule with a date and numbers, not a quote."""
    found = owner_quotes()
    assert not found, (
        "a document quotes beside the word 'owner'; state the decision as a "
        "rule with its date and numbers instead:\n" + "\n".join(found))


def test_no_document_calls_a_person_verbatim():
    """AGENTS.md: nobody's words are recorded, verbatim or otherwise."""
    found = verbatim_words()
    assert not found, (
        "a document records someone's words verbatim:\n" + "\n".join(found))
