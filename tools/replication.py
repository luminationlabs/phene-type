#!/usr/bin/env python3
"""The replication set, by ROLE — what every probe's ``--check`` measures on.

A reproduction guard's job is to prove that this code still reads what a probe
published.  No guard names a face -- naming one would give it a standing the
population's own selection rule does not (BOUNDARIES §2 rule 6).  What a guard
reads instead is:

* the **replication set** — the subset ``phene_type.evaluate.subsets``'s rule
  chooses, one medoid per style class — recomputed at run time, never read
  from a tracked file;
* addressed by **role** (``grotesque-representative``,
  ``serif-representative``, …), so no tool spells a face and a guard's columns
  survive the rule landing somewhere else;
* with the columns published against named faces **archived** rather than
  deleted, to ``refdata/replication-history/<tool>.json`` — gitignored, because
  they are per-face readings and BOUNDARIES §3 keeps those out of version
  control, and kept because deleting the numbers a probe published destroys
  what its guard guards.

A role whose font file is not on this machine is one fewer column, and the
guard says how many it read.  On a clean clone with no population there are
none, and the guard skips its reference half.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO = Path(__file__).resolve().parents[1]
for _candidate in (REPO, REPO / "src", REPO / "tools"):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from phene_type.evaluate import subsets                         # noqa: E402

REFDATA = REPO / "refdata"
#: Where a guard's previously published columns are kept.  Gitignored.
HISTORY = REFDATA / "replication-history"


def roles(subset: str = subsets.REPLICATION_SUBSET
          ) -> List[Tuple[str, str, str, Optional[str]]]:
    """``[(role, path, style class, sub-family)]``, present files only.

    Empty — rather than an exception — when the population is not on disk or
    the embedding has not been regenerated, so a guard degrades to "no
    reference column" instead of failing for a reason that is not its own.
    """
    try:
        found = subsets.reference_roles(subset, REFDATA)
    except (subsets.MissingEmbedding, subsets.MissingFaces,
            FileNotFoundError, KeyError):
        return []
    return [(role, str(path), klass, family)
            for role, path, klass, family in found]


def role_names(subset: str = subsets.REPLICATION_SUBSET) -> Tuple[str, ...]:
    """The roles a guard's ``EXPECTED`` should be keyed by, in order."""
    return tuple(role for role, _p, _k, _f in roles(subset))


def profiles(subset: str = subsets.REPLICATION_SUBSET,
             *, klass: Optional[str] = None) -> List[Tuple[str, object]]:
    """``[(role, SettlingProfile)]`` for the replication set.

    ``klass`` overrides the manifest's style class for every profile, which a
    probe wants only when its own reading depends on the class label; the
    default passes each face's real class.
    """
    from measure_settling import SettlingProfile              # heavy import

    out: List[Tuple[str, object]] = []
    for role, path, face_class, family in roles(subset):
        out.append((role, SettlingProfile(path, role, klass or face_class,
                                          family)))
    return out


def wide_profiles(subset: str = subsets.REPLICATION_SUBSET,
                  *, klass: Optional[str] = None) -> List[Tuple[str, object]]:
    """``[(role, WideProfile)]`` for probes that want the plainer profile."""
    import measure_wide as mw                                 # heavy import

    out: List[Tuple[str, object]] = []
    for role, path, face_class, family in roles(subset):
        out.append((role, mw.WideProfile(path, role, klass or face_class,
                                         family)))
    return out


def archive(tool: str, table: Dict[str, object], *, note: str = "",
            dated: str = "2026-09-07") -> Path:
    """Keep a guard's previously published per-face columns out of the tool.

    Writes ``refdata/replication-history/<tool>.json``.  Gitignored: the
    columns are per-face readings.  The tool's docstring
    points here, so the numbers a probe published are one path away rather
    than deleted.
    """
    HISTORY.mkdir(parents=True, exist_ok=True)
    path = HISTORY / f"{tool}.json"
    blob: Dict[str, object] = {}
    if path.is_file():
        blob = json.loads(path.read_text(encoding="utf-8"))
    blob.setdefault("tool", f"tools/{tool}.py")
    blob.setdefault("why", (
        "The reproduction-guard columns this tool published before the "
        "replication set became a selection rule's answer addressed by "
        "role. Kept because deleting the numbers a probe published destroys "
        "what its guard guards; gitignored because they are per-face "
        "readings (BOUNDARIES §3)."))
    blob.setdefault("archived", {})
    blob["archived"][dated] = {"note": note, "columns": table}
    path.write_text(json.dumps(blob, indent=1, sort_keys=True) + "\n",
                    encoding="utf-8")
    return path


def main(argv=None) -> int:
    """Print the replication set as a guard would see it."""
    found = roles()
    if not found:
        print("no replication set on this machine (fetch the population and "
              "regenerate the embedding with tools/style_space.py)")
        return 1
    for role, path, klass, family in found:
        print(f"{role:26s} {klass:10s} {os.path.relpath(path, REPO)}"
              + (f"  [{family}]" if family else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
