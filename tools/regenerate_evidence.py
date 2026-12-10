#!/usr/bin/env python3
"""Regenerate the evidence artifacts WHOLE, from the probes, in one command.

An evidence artifact is a *derived file* (BOUNDARIES §2 rule 7): it is
regenerated whole by this runner and verified by identity, a row exists while a
probe produces it and something cites it, and no landing order is asserted
anywhere.  Landing is this tool's, and this tool does not append: it runs every
probe's measurement over the population, collects every row each produces, and
writes both artifacts from nothing.

    python tools/regenerate_evidence.py            # write both artifacts
    python tools/regenerate_evidence.py --check    # regenerate, assert identity
    python tools/regenerate_evidence.py --remeasure  # ignore the per-face caches
    python tools/regenerate_evidence.py --no-cache   # ignore the per-PROBE cache
    python tools/regenerate_evidence.py --seed-rows R.json   # bootstrap, below

The per-probe cache
-------------------
``tools/probe_cache.py`` keys each probe's rows on three hashes -- the probe's
source closure under ``tools/``, the font manifest's digest, and the tree hash
of everything that says what to measure (``corpus/``, ``observations/``,
``genomes/``, ``src/phene_type/``, ``axes.yaml``).  A
probe whose three keys are unchanged reads its rows back instead of measuring
72 faces again.  It is a CACHE: gitignored, absent by default on a clone, and
its absence is a slower run and never a different number.  ``--no-cache``
ignores it; ``python tools/probe_cache.py --clear`` drops it.

The bootstrap order
-------------------
Seven of the twenty probes load the corpus, and the corpus loads the ledger,
whose row-read neutrals and ``derive:`` controls resolve against
``refdata/wide/verdicts.json`` -- the very file this runner writes.  That is a
cycle.  It is broken mechanically here, and a cloner never has to think
about it, because the artifact a cloner starts from is **tracked**:

1. **Phase 1** runs every probe against the tracked artifact, exactly as
   before.  The tracked artifact is the *scaffold*: it is version-controlled,
   so it is always present, and on a clone it is by definition the artifact
   this run is trying to reproduce.
2. **The scaffold check.**  Of the measures the ledger actually reads --
   :func:`ledger_read_measures`, taken from the ledger itself and not from a
   list anyone maintains -- the runner compares the scaffold's value with the
   value phase 1 just produced.  If none moved, the scaffold *was* the fresh
   artifact on every row that could have reached a probe, phase 2 is provably
   unnecessary, and it is SKIPPED with that reason printed.
3. **Phase 2** runs only when a ledger-read measure moved.  The fresh artifact
   is installed in place, every corpus-loading probe is re-run against it, and
   its rows must be what phase 1 produced.  The tracked pair is restored
   before the runner returns unless ``--write`` asked for it to be replaced.

The one case the scaffold cannot cover is a probe landing a row **no tracked
artifact carries yet** -- a ledger-read measure produced for the first time.
``--seed-rows <file>`` merges that probe's own rows into the scaffold for one
run, prints a loud banner saying the run is seeded, and makes phase 2
MANDATORY: the strict re-run against the fresh artifact is what proves the
seed was inert.  Nothing a cloner runs ever passes it.

The order
---------
``tools/probe.py``'s :data:`~probe.PROBES` is the fixed order the probes run
in, and it is where a new probe declares itself.  **The order matters only
for reproducibility, not for meaning.**  Rows are written sorted by measure
name, every row carries the ``batch`` string its probe stamps it with as
provenance of WHO produced it, and no row's position in the file says anything
at all.  The order is fixed so that two runs of this tool on one tree do the
same work in the same sequence.

Identity
--------
``--check`` regenerates into a temporary directory and asserts *object*
identity with the tracked files: the same set of measures, every row equal
field for field, the same domain entries and the same domains header.  It does
NOT assert byte identity, because file order carries no meaning here.  A
mismatch exits 1 with the measure, both values and -- where the runner can tell
-- why.

Orphans
-------
A row in the tracked artifact that NO probe in the registry produces is an
orphan: it is reported in its own section, never silently dropped and never
silently kept.  An orphan is a decision (re-land it from a probe that still
exists, or retire the row and the citations that bind to it), which is why
this tool reports and does not repair.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
import traceback
from typing import Dict, List, Optional, Sequence, Set, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import probe                                                  # noqa: E402
import probe_cache                                            # noqa: E402

ROOT, WIDE = probe.ROOT, probe.WIDE

VERDICTS = os.path.join(WIDE, "verdicts.json")
DOMAINS = os.path.join(WIDE, "domains.json")

#: The probes that load the corpus, and so resolve the ledger against the
#: artifact this runner writes.  These are the only ones phase 2 re-runs.
#:
#: Derived from the probe's OWN source rather than declared in a list anyone
#: maintains -- and deliberately not from its import closure, which
#: over-approximates to all twenty: every probe reaches
#: ``measure_shape_quality`` for ``bound_population()``, and *importing* a
#: module that can build our letters is not *loading the corpus*.  What is
#: scanned for is the probe itself naming the engine's corpus/genome loaders
#: or its build driver.  ``--bootstrap-order`` prints the answer, so a reader
#: never has to trust this comment.
_CORPUS_MARKERS = ("load_corpus(",
                   "load_genome(",
                   "api.build(",
                   "driver import build",
                   "from phene_type.schema import loader",
                   "from phene_type import api")


# ---------------------------------------------------------------------------
# the order
# ---------------------------------------------------------------------------

#: The probes, in the order they run.  One body, in ``tools/probe.py``: a
#: probe declares itself there and this runner iterates the registry.
PROBES = probe.PROBES


def order_table() -> str:
    """The registry, as the markdown table ``tools/README.md`` reproduces."""
    return probe.table()


# ---------------------------------------------------------------------------
# running them
# ---------------------------------------------------------------------------

class Collision(Exception):
    """Two probes produced the same measure."""


def ensure_generated_inputs() -> List[str]:
    """Build the GENERATED, gitignored inputs the probes read, if absent.

    One of them today: ``refdata/wide/faces.json``, the manifest's tag table.
    It is a cache of ``refdata/fonts.yaml``'s own columns, written by
    ``tools/fetch_fonts.py`` after a fetch -- so a tree whose fonts arrived
    any other way (a copy, a restore, a CI cache step) has every font and no
    index, and six probes read it with ``json.load(open(...))`` and nothing
    else, so a clean clone would fail on the missing index.

    A generated input is BUILT here rather than required, because the file it
    is generated from is tracked and a cloner cannot be expected to know which
    tool happens to write which cache.  Returns what it built, for the log.
    """
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from phene_type.model.population import (                  # noqa: E402
        CACHE_NAME, write_face_index)

    built: List[str] = []
    index = os.path.join(WIDE, CACHE_NAME)
    if not os.path.exists(index):
        write_face_index(os.path.join(ROOT, "refdata"))
        built.append(os.path.relpath(index, ROOT))
    if built:
        print(f"generated the gitignored input(s) the probes read and this "
              f"tree lacked: {', '.join(built)}", flush=True)
    return built


def run_probes(remeasure: bool = False,
               only: Optional[Sequence[str]] = None,
               use_cache: bool = True
               ) -> Tuple[List[Dict], Dict[str, Dict], Dict[str, str],
                          List[Tuple[str, str]]]:
    """Run every probe in the registry (``tools/probe.py``'s ``PROBES``).

    Returns ``(rows, domain entries, measure -> tool, failures)``.  A probe's
    rows are what its ``official_run()`` returns under ``"rows"``; its domain
    entries are ``"domains"``, filtered to the measures it actually landed (a
    probe may type a measure it then holds back).

    **A probe that RAISES does not stop the run.**  It is recorded in
    ``failures`` and reported at the end with its traceback's last line, and
    the rows it would have produced come out as orphans.  A runner that aborted
    on the first broken tool would report nothing about the other fourteen.
    """
    ensure_generated_inputs()
    rows: List[Dict] = []
    domains: Dict[str, Dict] = {}
    produced_by: Dict[str, str] = {}
    failures: List[Tuple[str, str]] = []
    for spec in PROBES:
        mod_name, what = spec.module, spec.what
        if only and mod_name not in only:
            continue
        started = time.time()
        print(f"\n=== {mod_name}: {what}", flush=True)
        cached = probe_cache.read(mod_name) if use_cache else None
        if cached is not None:
            blob = cached
            print(f"--- {mod_name}: {len(blob['rows'])} row(s) from the "
                  f"per-probe cache (key unchanged)", flush=True)
            _collect(blob, mod_name, rows, domains, produced_by)
            continue
        try:
            blob = spec.load().official_run(remeasure=remeasure)
        except BaseException as exc:                    # noqa: BLE001
            traceback.print_exc()
            failures.append((mod_name, f"{type(exc).__name__}: {exc}"))
            print(f"--- {mod_name}: FAILED after "
                  f"{time.time() - started:.1f}s", flush=True)
            continue
        got = _collect(blob, mod_name, rows, domains, produced_by)
        if use_cache:
            probe_cache.write(mod_name, blob)
        print(f"--- {mod_name}: {len(got)} row(s) in "
              f"{time.time() - started:.1f}s", flush=True)
    return rows, domains, produced_by, failures


def _collect(blob: Dict, mod_name: str, rows: List[Dict],
             domains: Dict[str, Dict], produced_by: Dict[str, str]
             ) -> List[Dict]:
    """Fold one probe's blob into the run's rows, domains and ownership map."""
    got = list(blob["rows"])
    landed = {r["measure"] for r in got}
    for r in got:
        m = r["measure"]
        if m in produced_by:
            raise Collision(
                f"{m}: produced by both {produced_by[m]} and {mod_name}")
        produced_by[m] = mod_name
    rows.extend(got)
    for measure, entry in (blob.get("domains") or {}).items():
        if measure in landed:
            domains[measure] = entry
    return got


# ---------------------------------------------------------------------------
# the bootstrap order
# ---------------------------------------------------------------------------

_ROW_CALL = re.compile(r"row\(\s*([A-Za-z0-9_@.\-]+)\s*\)")


def ledger_read_measures() -> Set[str]:
    """Every population measure the LEDGER resolves a value from.

    Taken from the ledger itself, never from a list anyone maintains: a
    ``neutral`` that states no ``value:`` reads its own key's row, and a
    ``control`` with a ``derive:`` reads every ``row(<key>)`` in the
    expression.  These are the measures -- and the only ones -- that can
    reach a probe through the corpus, which is what makes the scaffold check
    below sound.
    """
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from phene_type.schema.loader import ledger_path          # noqa: E402
    from phene_type.schema.observed import load_observations  # noqa: E402

    ledger = load_observations(ledger_path())
    out: Set[str] = set()
    for row in ledger.rows.values():
        if getattr(row, "row_read", False):
            out.add(row.key)
        derive = getattr(row, "derive", None)
        if derive:
            out.update(_ROW_CALL.findall(str(derive)))
    return out


def corpus_loading_probes() -> List[str]:
    """The registry's probes that load the corpus, derived from source."""
    out: List[str] = []
    for spec in PROBES:
        try:
            text = open(os.path.join(HERE, spec.module + ".py"),
                        encoding="utf-8").read()
        except OSError:
            continue
        if any(marker in text for marker in _CORPUS_MARKERS):
            out.append(spec.module)
    return out


def _by_measure(rows: Sequence[Dict]) -> Dict[str, Dict]:
    return {r["measure"]: r for r in rows}


def scaffold_moved(fresh: Sequence[Dict], scaffold_path: str = VERDICTS
                   ) -> List[str]:
    """Ledger-read measures whose value differs between scaffold and *fresh*.

    Empty means phase 2 is provably unnecessary: every row a probe could have
    read through the corpus was already what this run produces.
    """
    try:
        tracked = _by_measure(json.load(open(scaffold_path)))
    except (OSError, ValueError):
        return sorted({r["measure"] for r in fresh})
    new = _by_measure(fresh)
    moved = []
    for measure in sorted(ledger_read_measures()):
        old_row, new_row = tracked.get(measure), new.get(measure)
        if old_row is None or new_row is None or old_row != new_row:
            moved.append(measure)
    return moved


def seed_scaffold(seed_path: str) -> List[str]:
    """Merge *seed_path*'s rows into the tracked artifact, in place.

    The bootstrap escape hatch for a ledger-read measure produced for the
    first time: the corpus cannot load without the row and the row cannot
    exist without the corpus.  Returns the measures it added.  The caller restores
    the tracked pair; phase 2 is what proves the seed was inert.
    """
    seeded = json.load(open(seed_path))
    rows = seeded["rows"] if isinstance(seeded, dict) else seeded
    tracked = json.load(open(VERDICTS))
    have = {r["measure"] for r in tracked}
    added = [r["measure"] for r in rows if r["measure"] not in have]
    merged = tracked + [r for r in rows if r["measure"] not in have]
    merged.sort(key=lambda r: r["measure"])
    with open(VERDICTS, "w") as fh:
        json.dump(merged, fh, indent=1)
    return added


def _install(rows: Sequence[Dict], domains: Dict) -> Tuple[bytes, bytes]:
    """Write *rows*/*domains* over the tracked pair; return what was there."""
    before = (open(VERDICTS, "rb").read(), open(DOMAINS, "rb").read())
    write(rows, domains, VERDICTS, DOMAINS)
    return before


def _restore(before: Tuple[bytes, bytes]) -> None:
    open(VERDICTS, "wb").write(before[0])
    open(DOMAINS, "wb").write(before[1])


def _rerun_in_a_fresh_process(modules: Sequence[str], remeasure: bool
                              ) -> Tuple[List[Dict], List[Tuple[str, str]]]:
    """Run *modules* again in a NEW interpreter, and return their rows.

    A fresh process, not a second call in this one, and that is the whole
    point of phase 2.  ``phene_type.schema.observed._bound_population`` is
    ``lru_cache``d and the corpus loader has caches of its own, so a probe
    re-run in the same interpreter would re-read the artifact it read the
    first time, from memory, and the check would pass by construction.  The
    child starts cold and reads the artifact that is on disk, which is the
    one phase 1 just produced.
    """
    import subprocess

    dump = os.path.join(tempfile.mkdtemp(prefix="phene-type-phase2-"),
                        "rows.json")
    env = dict(os.environ)
    src = os.path.join(ROOT, "src")
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"]
                               if env.get("PYTHONPATH") else "")
    argv = [sys.executable, os.path.abspath(__file__),
            "--probes", ",".join(modules), "--dump", dump]
    if remeasure:
        argv.append("--remeasure")
    done = subprocess.run(argv, cwd=ROOT, env=env)
    if done.returncode != 0 or not os.path.exists(dump):
        return [], [("phase 2", f"the re-run process exited "
                                f"{done.returncode}")]
    blob = json.load(open(dump))
    return list(blob["rows"]), [tuple(f) for f in blob.get("failures", [])]


def build(remeasure: bool = False, use_cache: bool = True,
          seed_rows: Optional[str] = None
          ) -> Tuple[List[Dict], Dict, Dict[str, str], List[Tuple[str, str]]]:
    """The two artifacts, whole, plus the row -> tool map and any failures.

    Runs phase 1 against the tracked scaffold, then phase 2 -- the strict
    re-run of every corpus-loading probe against the fresh artifact -- when
    the scaffold check says a ledger-read measure moved, or when the run was
    seeded.  See the module docstring for why that is the whole of it.
    """
    import measure_settling as msx

    seeded: List[str] = []
    saved: Optional[Tuple[bytes, bytes]] = None
    if seed_rows:
        saved = (open(VERDICTS, "rb").read(), open(DOMAINS, "rb").read())
        seeded = seed_scaffold(seed_rows)
        print("=" * 74)
        print(f"SEEDED RUN: {len(seeded)} measure(s) merged into the scaffold "
              f"from {seed_rows} so the corpus can load.")
        print("Phase 2 is MANDATORY and is what proves the seed was inert.")
        print("=" * 74, flush=True)

    try:
        rows, domain_entries, produced_by, failures = run_probes(
            remeasure, use_cache=use_cache)
    finally:
        if saved is not None:
            _restore(saved)
    rows.sort(key=lambda r: r["measure"])
    missing = sorted({r["measure"] for r in rows} - set(domain_entries))
    if missing:
        raise SystemExit("domains: no entry for "
                         + ", ".join(missing[:20])
                         + (f" (+{len(missing) - 20} more)"
                            if len(missing) > 20 else ""))
    domains = {
        # the module that owns the vocabulary, the reference rules and the
        # per-measure typing every entry below is built from; this runner is
        # the file's writer, not the author of what it says.
        "generated_by": "tools/measure_settling.py",
        "doc": msx.DOMAINS_DOC,
        "vocabulary": msx.DOMAIN_VOCABULARY,
        "reference_rules": [{"suffix": s_, "reference": r_, "axis": a_}
                            for s_, (r_, a_) in msx.REFERENCE_RULES],
        "measures": {m: domain_entries[m] for m in sorted(domain_entries)},
    }

    if failures:
        print("\nPHASE 2 SKIPPED: phase 1 had failures, so there is no "
              "artifact to verify against.", flush=True)
        return rows, domains, produced_by, failures

    moved = scaffold_moved(rows)
    loaders = corpus_loading_probes()
    if not moved and not seeded:
        print(f"\nPHASE 2 SKIPPED: none of the "
              f"{len(ledger_read_measures())} measure(s) the ledger reads "
              f"moved between the tracked scaffold and this run, so no "
              f"corpus-loading probe can have read a different number.",
              flush=True)
        return rows, domains, produced_by, failures

    why = ("the run was seeded" if seeded else
           f"{len(moved)} ledger-read measure(s) moved: "
           + ", ".join(moved[:8]) + ("…" if len(moved) > 8 else ""))
    print(f"\n{'=' * 74}\nPHASE 2 -- {why}.\nRe-running {len(loaders)} "
          f"corpus-loading probe(s) against the artifact phase 1 produced.\n"
          f"{'=' * 74}", flush=True)
    before = _install(rows, domains)
    try:
        probe_cache.clear(loaders)
        again, again_failed = _rerun_in_a_fresh_process(loaders, remeasure)
    finally:
        _restore(before)
    if again_failed:
        failures.extend(again_failed)
        return rows, domains, produced_by, failures
    first = {r["measure"]: r for r in rows
             if produced_by.get(r["measure"]) in set(loaders)}
    second = _by_measure(again)
    drift = sorted(m for m in set(first) | set(second)
                   if first.get(m) != second.get(m))
    if drift:
        print(f"\nBOOTSTRAP DRIFT -- {len(drift)} row(s) of the "
              f"corpus-loading probes changed when they were re-run against "
              f"the artifact phase 1 produced.  The probe's own reading "
              f"depends on a ledger value its own rows determine, which is a "
              f"cycle this runner cannot close:")
        for m in drift[:20]:
            print(f"    ~ {m}")
        failures.append(("phase 2", f"{len(drift)} row(s) drifted"))
    else:
        print(f"\nPHASE 2 IDENTICAL: all {len(second)} row(s) of the "
              f"{len(loaders)} corpus-loading probe(s) are what phase 1 "
              f"produced, read against the fresh artifact.", flush=True)
    return rows, domains, produced_by, failures


def write(rows: Sequence[Dict], domains: Dict, verdicts_path: str,
          domains_path: str) -> None:
    # Keys sorted, as in domains.json: a row's keys come in whatever order
    # its probe built them, and a cached row or a reworked probe would
    # otherwise rewrite a row whose values did not move.
    with open(verdicts_path, "w") as fh:
        json.dump(list(rows), fh, indent=1, sort_keys=True)
    with open(domains_path, "w") as fh:
        json.dump(domains, fh, indent=1, sort_keys=True)


# ---------------------------------------------------------------------------
# the identity check
# ---------------------------------------------------------------------------

def _fmt(value: object, width: int = 72) -> str:
    text = json.dumps(value, sort_keys=True, default=str)
    return text if len(text) <= width else text[:width - 1] + "…"


def diff_rows(tracked: Sequence[Dict], fresh: Sequence[Dict],
              produced_by: Dict[str, str]) -> Tuple[List[str], List[str]]:
    """(report lines, orphan measures).  Empty report lines == identical."""
    old = {r["measure"]: r for r in tracked}
    new = {r["measure"]: r for r in fresh}
    orphans = sorted(set(old) - set(new))
    appeared = sorted(set(new) - set(old))
    lines: List[str] = []

    if appeared:
        lines.append(f"{len(appeared)} measure(s) the probes produce that the "
                     f"tracked artifact does not carry:")
        for m in appeared:
            lines.append(f"    + {m}   (from {produced_by.get(m, '?')}, "
                         f"batch {new[m].get('batch')!r})")

    moved: List[Tuple[str, List[str]]] = []
    for m in sorted(set(old) & set(new)):
        a, b = old[m], new[m]
        fields = sorted(set(a) | set(b))
        deltas = []
        for f in fields:
            if f not in a:
                deltas.append(f"      {f}: (absent) -> {_fmt(b[f])}")
            elif f not in b:
                deltas.append(f"      {f}: {_fmt(a[f])} -> (absent)")
            elif a[f] != b[f]:
                deltas.append(f"      {f}: {_fmt(a[f])} -> {_fmt(b[f])}")
        if deltas:
            moved.append((m, deltas))
    if moved:
        lines.append(f"{len(moved)} row(s) whose fields moved "
                     f"(tracked -> regenerated):")
        for m, deltas in moved:
            lines.append(f"    ~ {m}   (from {produced_by.get(m, '?')})")
            lines.extend(deltas)
    return lines, orphans


def diff_domains(tracked: Dict, fresh: Dict) -> List[str]:
    lines: List[str] = []
    a, b = tracked["measures"], fresh["measures"]
    gone, new = sorted(set(a) - set(b)), sorted(set(b) - set(a))
    if gone:
        lines.append(f"domains: {len(gone)} entry/entries only in the tracked "
                     f"file: " + ", ".join(gone))
    if new:
        lines.append(f"domains: {len(new)} entry/entries only in the "
                     f"regenerated file: " + ", ".join(new))
    moved = [m for m in sorted(set(a) & set(b)) if a[m] != b[m]]
    if moved:
        lines.append(f"domains: {len(moved)} entry/entries whose typing moved:")
        for m in moved:
            lines.append(f"    ~ {m}")
            for f in sorted(set(a[m]) | set(b[m])):
                if a[m].get(f) != b[m].get(f):
                    lines.append(f"      {f}: {_fmt(a[m].get(f))} -> "
                                 f"{_fmt(b[m].get(f))}")
    for key in ("doc", "vocabulary", "reference_rules", "generated_by"):
        if tracked.get(key) != fresh.get(key):
            lines.append(f"domains: header key {key!r} moved")
    return lines


def check(remeasure: bool = False, use_cache: bool = True,
          seed_rows: Optional[str] = None) -> int:
    rows, domains, produced_by, failures = build(remeasure, use_cache,
                                                 seed_rows)
    tmp = tempfile.mkdtemp(prefix="phene-type-evidence-")
    v_path = os.path.join(tmp, "verdicts.json")
    d_path = os.path.join(tmp, "domains.json")
    write(rows, domains, v_path, d_path)
    fresh_rows = json.load(open(v_path))
    fresh_domains = json.load(open(d_path))
    tracked_rows = json.load(open(VERDICTS))
    tracked_domains = json.load(open(DOMAINS))

    print("\n" + "=" * 74)
    print(f"regenerated {len(fresh_rows)} row(s) over "
          f"{len(PROBES)} probe(s); tracked artifact carries "
          f"{len(tracked_rows)}")
    print(f"wrote the regenerated pair to {tmp}")
    print("=" * 74)

    lines, orphans = diff_rows(tracked_rows, fresh_rows, produced_by)
    lines += diff_domains(tracked_domains, fresh_domains)

    if failures:
        print(f"\nPROBES THAT DID NOT RUN -- {len(failures)}.  Their rows are "
              f"reported as orphans below, but they are NOT orphans: the tool "
              f"exists and raised.")
        for mod_name, why in failures:
            print(f"    ! tools/{mod_name}.py: {why}")

    if orphans:
        print(f"\nORPHANS -- {len(orphans)} tracked row(s) NO probe in the "
              f"order table produces:")
        for m in orphans:
            row = next(r for r in tracked_rows if r["measure"] == m)
            print(f"    - {m}   batch {row.get('batch')!r}  "
                  f"corpus {row.get('corpus')!r}  n {row.get('n')}")

    if not lines and not orphans and not failures:
        print("\nIDENTICAL: every measure, every row and every domain entry "
              "of the tracked artifact is what the probes produce.")
        return 0

    if lines:
        print("\nDISCREPANCIES")
        print("-" * 74)
        for line in lines:
            print(line)
    print(f"\nsummary: {len(failures)} probe(s) that raised, "
          f"{len(orphans)} orphan(s), "
          f"{sum(1 for line in lines if line.startswith('    ~ '))} moved "
          f"row(s)/entry(ies), "
          f"{sum(1 for line in lines if line.startswith('    + '))} new row(s)")
    print("The tracked artifact was NOT touched.  Which side is right has to "
          "be decided: a probe whose method drifted, a row landed on an "
          "older population, or a row no tool produces any more.")
    return 1


# ---------------------------------------------------------------------------

def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true",
                    help="regenerate to a temp path and assert object "
                         "identity with the tracked artifacts")
    ap.add_argument("--remeasure", action="store_true",
                    help="ignore the gitignored per-face caches and re-run "
                         "every base/settling probe over every face")
    ap.add_argument("--order", action="store_true",
                    help="print the order table and exit")
    ap.add_argument("--no-cache", action="store_true",
                    help="ignore the per-PROBE cache (tools/probe_cache.py) "
                         "and re-measure every probe")
    ap.add_argument("--seed-rows", metavar="FILE",
                    help="bootstrap: merge FILE's rows into the scaffold for "
                         "this run so the corpus can load, and make phase 2 "
                         "mandatory")
    ap.add_argument("--bootstrap-order", action="store_true",
                    help="print the corpus-loading probes and the measures "
                         "the ledger reads, and exit")
    ap.add_argument("--probes", metavar="A,B",
                    help="run only these probes (phase 2's own entry point; "
                         "use with --dump)")
    ap.add_argument("--dump", metavar="FILE",
                    help="write the run's rows and failures to FILE as JSON")
    args = ap.parse_args(argv)

    if args.probes:
        only = [name.strip() for name in args.probes.split(",")
                if name.strip()]
        rows, domains_, _p, failures = run_probes(
            args.remeasure, only=only, use_cache=not args.no_cache)
        if args.dump:
            with open(args.dump, "w") as fh:
                json.dump({"rows": rows, "domains": domains_,
                           "failures": [list(f) for f in failures]}, fh)
        return 1 if failures else 0

    if args.order:
        print(order_table())
        return 0
    if args.bootstrap_order:
        loaders = corpus_loading_probes()
        reads = sorted(ledger_read_measures())
        print(f"corpus-loading probes -- phase 2 re-runs these "
              f"({len(loaders)} of {len(PROBES)}):")
        for name in loaders:
            print(f"    tools/{name}.py")
        print(f"\nmeasures the ledger reads -- the scaffold check compares "
              f"these ({len(reads)}):")
        for measure in reads:
            print(f"    {measure}")
        return 0
    use_cache = not args.no_cache
    if args.check:
        return check(args.remeasure, use_cache, args.seed_rows)

    rows, domains, _produced_by, failures = build(args.remeasure, use_cache,
                                                  args.seed_rows)
    if failures:
        # Writing the artifacts from a partial run would DELETE the rows of
        # every probe that raised.  Refuse, name them, change nothing.
        print("\nREFUSING TO WRITE: "
              f"{len(failures)} probe(s) in the order table raised, so this "
              f"run does not have every row the artifact needs.")
        for mod_name, why in failures:
            print(f"    ! tools/{mod_name}.py: {why}")
        return 1
    write(rows, domains, VERDICTS, DOMAINS)
    print(f"\nwrote {os.path.relpath(VERDICTS, ROOT)} "
          f"({len(rows)} rows, sorted by measure) and "
          f"{os.path.relpath(DOMAINS, ROOT)} "
          f"({len(domains['measures'])} entries)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
