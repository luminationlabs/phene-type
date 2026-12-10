#!/usr/bin/env python3
"""Show — and cache — what the reference-subset rule chooses.

The rule itself is a **library function**, ``phene_type.evaluate.subsets``,
because every consumer runs it at run time: the probe tools' reproduction
guards, TEST-PLAN §a/§b/§c, and this CLI.  Its answer is never an authority on
disk.  This tool exists to *look* at the answer and to leave a readable copy
of it in ``refdata/wide/subsets.json`` — a **cache**, gitignored, which
nothing reads as truth and whose absence changes no behaviour.

Read ``phene_type/evaluate/subsets.py`` for the rule, why k is what it is at
each scope, and why the answer is published as roles rather than face names.

Usage::

    python tools/select_subset.py                   # both subsets, cached
    python tools/select_subset.py --subset class-1  # just the replication set
    python tools/select_subset.py --check           # recompute vs the cache
    python tools/select_subset.py --no-cache        # print only

``--check`` is the reproduction guard for the rule itself: it recomputes every
subset the cache holds and diffs the roles.  Without the cache it says so and
prints what the rule chooses now, which is the honest answer for a clone that
has just fetched the population.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for candidate in (REPO, REPO / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from phene_type.evaluate import subsets as rule                    # noqa: E402

REFDATA = REPO / "refdata"
CACHE = REFDATA / "wide" / rule.CACHE_NAME

#: What the cache is, written into it, so a reader who finds the file cannot
#: mistake it for the source of truth.
CACHE_NOTE = (
    "CACHE, NOT AN AUTHORITY. Written by tools/select_subset.py; gitignored. "
    "Every consumer — the probe guards' --check, TEST-PLAN §a/§b/§c — calls "
    "phene_type.evaluate.subsets.select_subset() at run time and never reads "
    "this file. Deleting it changes nothing."
)


def describe(record: dict) -> str:
    lines = [f"{record['name']}: {record['scope']} scope, k={record['k']}, "
             f"seed={record['seed']}, over {record['n_candidates']} candidates"]
    members = {m["role"]: m for m in record.get("members", [])}
    for role, member in record["roles"].items():
        line = f"    {role:26s} {member['face']:20s} {member['class']:15s}"
        stats = members.get(role)
        if stats:
            line += (f" class of {stats['n_class']:3d}, total distance "
                     f"{stats['total_distance_to_class']}, mean "
                     f"{stats['mean_distance_to_class']}, runner-up "
                     f"{stats['runner_up']} at "
                     f"{stats['runner_up_total_distance']}")
        else:
            line += f" cluster of {record['cluster_sizes'][member['face']]}"
        lines.append(line)
    if "mean_distance_to_medoid" in record:
        lines.append(f"  mean distance to medoid "
                     f"{record['mean_distance_to_medoid']}, max "
                     f"{record['max_distance_to_medoid']}, "
                     f"{record['swaps']} swaps")
    return "\n".join(lines)


def write_cache(records: dict, path: Path = CACHE) -> Path:
    blob = {
        "generated_by": "tools/select_subset.py",
        "note": CACHE_NOTE,
        "rule": "phene_type.evaluate.subsets",
        "design": "docs/research/EVALUATION-POPULATION.md §2.1",
        "charter": "BOUNDARIES §2 rule 6 — subsets are selected, never picked",
        "subsets": dict(sorted(records.items())),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(blob, indent=2, sort_keys=False) + "\n",
                    encoding="utf-8")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--subset", action="append", default=None,
                    help="a rule name (default: every rule there is)")
    ap.add_argument("--refdata", type=Path, default=REFDATA)
    ap.add_argument("--out", type=Path, default=CACHE)
    ap.add_argument("--no-cache", action="store_true",
                    help="print the answer and write nothing")
    ap.add_argument("--check", action="store_true",
                    help="recompute every cached subset and diff its roles")
    args = ap.parse_args(argv)

    names = args.subset or sorted(rule.RULES)
    if args.check:
        path = Path(args.out)
        if not path.is_file():
            print(f"{os.path.relpath(path, REPO)}: no cache (it is "
                  f"gitignored and nothing reads it) — the rule now chooses:")
            for name in names:
                print(describe(rule.select_subset(name, args.refdata)))
            return 0
        cached = json.loads(path.read_text(encoding="utf-8"))["subsets"]
        bad = 0
        for name, entry in cached.items():
            got = rule.select_subset(name, args.refdata)
            want = {r: m["face"] for r, m in entry["roles"].items()}
            now = {r: m["face"] for r, m in got["roles"].items()}
            same = want == now
            print(f"{name}: {'OK' if same else 'DIFFERS'}")
            if not same:
                bad += 1
                print(f"  cached: {want}")
                print(f"  now:    {now}")
        return 1 if bad else 0

    records = {}
    for name in names:
        record = rule.select_subset(name, args.refdata)
        records[name] = record
        print(describe(record))
    if not args.no_cache:
        path = write_cache(records, Path(args.out))
        print(f"cached (gitignored) {os.path.relpath(path, REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
