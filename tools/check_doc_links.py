#!/usr/bin/env python3
"""No kept document links to a document that is not there.

Archived records live under `history/`, which is **gitignored**: a clone
does not have it.  That makes a class of drift possible — a kept document
sending its reader to a file the reader cannot open — and a class that can
recur is a class worth gating (the precedent is
`tests/test_doc_status.py`'s own opening note).

The rule this tool holds:

* a `.md` path a kept document names must **resolve in the tracked tree**; or
* if it names an **archived** record, the citation must **say so** — the word
  "archiv" within two lines of the citation (`(archived; see history/)` on the
  first in each file, `(archived)` after that); or
* it is a finding.

Resolution is against `git ls-files`, never against the working tree: the
working tree of the machine that did the archiving still has `history/`,
and a clone does not. `_SKIP` names the files that are not judged by the rule,
each with the reason it is not.

Usage::

    python tools/check_doc_links.py            # report, exit 1 on a finding
    python tools/check_doc_links.py --verbose  # and list what it checked
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: The records archived to `history/docs/research/`.
#: This list is machine-readable in one place; it is not read off the
#: filesystem, deliberately,
#: because the filesystem that matters here is a clone's and a clone has no
#: `history/` to read.
ARCHIVED_H2: frozenset[str] = frozenset({
    "ADOPTION-WIDE2.md", "APERTURE-TERMINAL.md", "API-DESIGN.md",
    "AUDIT-001-literals.md", "CAP-WIDTH.md", "CORNER-RULE.md",
    "DIGIT-VARIANTS.md", "DOT-FAMILY-SIZE.md", "DSL-REVIEW.md",
    "HUMANIST-CUT.md", "J-HOOK.md", "J-TAIL.md", "LANGUAGE-GAPS.md",
    "LANGUAGE-GAPS-2.md", "LANGUAGE-GAPS-3.md", "LEDGER-OFFSETS.md",
    "M-CORNER.md", "MEASUREMENT-HISTORY.md", "MIGRATION-V2.md",
    "NO-ROW-DIALS.md", "NOMENCLATURE.md", "PROBE-BATCH.md", "PUNCTUATION.md",
    "R-WIDTH.md", "RELEASE-ARC.md", "RENDER-FEEDBACK.md", "RESEARCH-NOTES.md",
    "REVIEW-V2.md", "REVIEW-V21.md", "SEED-QUEUE.md", "SERIF-ROUND.md",
    "TITTLE-OVERHANG.md", "WIDTH-ADAPTERS.md",
})

#: The two review packages archived to `history/docs/`.  A second list rather
#: than folded into the one above, so that each set can be read back against
#: its own names.
ARCHIVED_H3: frozenset[str] = frozenset({
    "REVIEW-001.md", "STATUS-REVIEW.md",
})

#: The one record archived to `history/refdata/metrics/` — the v1 fit set's
#: own measured table.  Nothing regenerates it: its renderer was archived and
#: the per-face profiles it was rendered from are out of
#: version control, so it is a shipped number that can no longer be read from
#: the population.  A third list, for the same reason as the second.
ARCHIVED_H6: frozenset[str] = frozenset({
    "summary.md",
})

#: The twelve documents the documentation pass archived:
#: `docs/MILESTONES.md` and `docs/LESSONS.md`, the two language documents --
#: whose normative halves were merged into `docs/DESCRIPTION-SPEC.md` -- and
#: the seven records left in `docs/research/`.  A fourth list, for the same
#: reason as the second.
ARCHIVED_P3: frozenset[str] = frozenset({
    "MILESTONES.md", "LESSONS.md", "LANGUAGE-V2.md", "LANGUAGE-V21.md",
    "CONSOLIDATION.md", "FACT3-RETIREMENT.md", "LEDGER-PROVENANCE.md",
    "PUBLICATION-SCRUB.md", "REMAINING-SEEDS.md", "REPRODUCIBILITY.md",
    "RUNNER.md", "WIDE3-PROTOCOL.md",
})

#: Every archived record, whichever list holds it.  This is what the rule below
#: and `tests/test_doc_status.py` read.
ARCHIVED: frozenset[str] = (ARCHIVED_H2 | ARCHIVED_H3 | ARCHIVED_H6
                            | ARCHIVED_P3)

#: Files the rule does not judge, each with the reason.
_SKIP: dict[str, str] = {
    "docs/PLAN.md":
        "the plan itself — it names the documents it archived, by definition, "
        "and is not a document a reader is sent to for reference",
}

#: A `.md` path a kept document is RIGHT to name although it is not in the
#: tree, each with the reason it may be.  The precedent, and the discipline, is
#: `tests/test_doc_status.py`'s ALLOWED_ABSENT: a gate that needs an exception
#: states the exception by name, never by weakening the rule.  No entry here is
#: an archived record.
ALLOWED_ABSENT: dict[tuple[str, str], str] = {
    ("docs/research/EVALUATION-POPULATION.md", "envelope.md"):
        "a CLI OUTPUT filename (`envelope.json` / `envelope.md` under "
        "`build/`), not a document in the tree",
}

#: How far from the citation the "archived" marker may sit.  Two lines, because
#: a hard-wrapped paragraph puts the marker on the sentence and the path on the
#: line after it.  The precedent is `test_doc_status.py`'s ledger-path window.
_WINDOW = 2

#: A backticked `X.md`, or a markdown link's `](X.md)` target.
_TOKEN = re.compile(
    r"`([A-Za-z0-9_][A-Za-z0-9_./-]*\.md)`"
    r"|\]\(([A-Za-z0-9_][A-Za-z0-9_./-]*\.md)\)")


def _tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files", "*.md"], cwd=ROOT, check=True,
                         capture_output=True, text=True).stdout.split()
    # A tracked path that is not on disk is one an archiving sweep has moved
    # out and not committed yet; a clone would not have it either, so it is not
    # evidence that a link resolves.
    return sorted(rel for rel in out if (ROOT / rel).is_file())


def _resolves(token: str, tracked: set[str]) -> bool:
    token = token.lstrip("./")
    return any(f == token or f.endswith("/" + token) for f in tracked)


def check(verbose: bool = False) -> list[str]:
    tracked = _tracked()
    files = set(tracked)
    scanned = [p for p in tracked
               if p == "README.md" or p.startswith(("docs/", "observations/"))]
    findings: list[str] = []

    for rel in scanned:
        if rel in _SKIP:
            continue
        lines = (ROOT / rel).read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            for match in _TOKEN.finditer(line):
                token = match.group(1) or match.group(2)
                if _resolves(token, files):
                    continue
                if (rel, token) in ALLOWED_ABSENT:
                    continue
                name = token.rsplit("/", 1)[-1]
                if name not in ARCHIVED:
                    findings.append(
                        f"{rel}:{i + 1} links `{token}`, which is not in the "
                        f"tree and is not an archived record")
                    continue
                window = "\n".join(
                    lines[max(0, i - _WINDOW):i + _WINDOW + 1]).lower()
                if "archiv" in window:
                    continue
                findings.append(
                    f"{rel}:{i + 1} names the archived record `{token}` "
                    f"without saying it is archived")

    if verbose:
        print(f"  scanned {len(scanned)} tracked markdown document(s)")
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    findings = check(verbose=args.verbose)
    if findings:
        print("doc links: %d finding(s)" % len(findings))
        for line in findings:
            print("  " + line)
        return 1
    print("doc links: every link in every kept document resolves or is "
          "marked archived")
    return 0


if __name__ == "__main__":
    sys.exit(main())
