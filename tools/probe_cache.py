#!/usr/bin/env python3
"""The per-probe row cache the evidence runner reads.

A probe's rows are a *pure function of three things*: the probe's own code,
the reference faces it measures, and the corpus/ledger/genome/engine tree it
reads to know WHAT to measure.  This module makes that statement mechanical.
It hashes all three, and a probe whose three hashes are unchanged since the
last run has its rows read back instead of re-measured.

    key = (probe, fonts, engine)

``probe``
    SHA-256 over the probe's own source file **and every module under
    ``tools/`` it imports, transitively**, each hashed with its basename.  A
    probe is not one file: ``measure_junction_angle`` reaches fourteen other
    modules, and a change in any of them can move a row.

``fonts``
    SHA-256 over ``refdata/fonts.yaml``.  The manifest carries a digest per
    face, and ``phene-type fonts check`` -- stage (a) of the driver, which
    runs *before* this cache is consulted -- is what binds those digests to
    the bytes on disk.  So hashing the manifest is hashing the population,
    and it costs one file read rather than 78.

``engine``
    SHA-256 over the tracked content of ``corpus/``, ``observations/``,
    ``genomes/``, ``src/phene_type/`` and ``axes.yaml``.

**Why the third key, when the first two look sufficient.**  Reading a probe's
rows back whenever the fonts are unchanged assumes a probe's rows are a
function of the fonts alone.  They are not: every one of the twenty probes imports ``phene_type`` (directly
or through ``measure_wide``), and several ask the corpus which nodes, edges
and alternates exist before deciding what to measure.  A key without the
engine tree would serve a stale row after a corpus edit -- silently, which is
the one failure mode a reproducibility cache may not have.  The runner cannot
split a probe's population half from its ``ours/*`` half without a new
``official_run`` contract in twenty tools, so the cache is whole-probe and
the third key is what makes it sound.  The cost is that the cache is warm
exactly when nothing at all changed, which is its actual use case: a
re-run over byte-identical content.

The cache is a CACHE.  It is gitignored, it is keyed on its own inputs, its
absence changes no number and is not an error, and
``tools/regenerate_evidence.py --no-cache`` ignores it.  The proof that it
changes no number is a cold run and a warm run of the runner producing the
same artifact.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

#: Where the cached rows live.  Under ``refdata/wide/`` with the other
#: gitignored per-probe sidecars, one file per probe.
CACHE_DIR = os.path.join(ROOT, "refdata", "wide", "_probe-cache")

#: The manifest whose digest is the population's identity.
MANIFEST = os.path.join(ROOT, "refdata", "fonts.yaml")

#: What the ``engine`` key hashes: everything a probe can read that decides
#: WHAT it measures.  Directories are walked; a file is hashed as itself.
ENGINE_PATHS: Tuple[str, ...] = (
    "corpus",
    "observations",
    "genomes",
    os.path.join("src", "phene_type"),
    "axes.yaml",
)

#: Files the engine walk skips: caches and compiled artifacts are not content.
_SKIP_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
_SKIP_SUFFIXES = (".pyc", ".pyo")


def _sha_file(path: str, digest: "hashlib._Hash") -> None:
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)


def _tools_closure(module: str) -> List[str]:
    """*module* and every ``tools/`` module it imports, transitively, sorted."""
    available = {name[:-3] for name in os.listdir(HERE) if name.endswith(".py")}
    seen: set = set()
    stack = [module]
    while stack:
        current = stack.pop()
        if current in seen or current not in available:
            continue
        seen.add(current)
        path = os.path.join(HERE, current + ".py")
        try:
            tree = ast.parse(open(path, encoding="utf-8").read())
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                stack.extend(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                stack.append(node.module.split(".")[0])
    return sorted(seen)


def probe_key(module: str) -> str:
    """The probe half of the key: its source closure under ``tools/``."""
    digest = hashlib.sha256()
    for name in _tools_closure(module):
        digest.update(name.encode() + b"\0")
        _sha_file(os.path.join(HERE, name + ".py"), digest)
    return digest.hexdigest()


def fonts_key() -> str:
    """The population half: the manifest's digest."""
    digest = hashlib.sha256()
    if os.path.exists(MANIFEST):
        _sha_file(MANIFEST, digest)
    else:                                   # a tree with no manifest at all
        digest.update(b"no manifest")
    return digest.hexdigest()


def _walk(paths: Iterable[str]) -> List[str]:
    out: List[str] = []
    for entry in paths:
        full = os.path.join(ROOT, entry)
        if os.path.isfile(full):
            out.append(entry)
            continue
        for dirpath, dirnames, filenames in os.walk(full):
            dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
            for name in sorted(filenames):
                if name.endswith(_SKIP_SUFFIXES):
                    continue
                out.append(os.path.relpath(os.path.join(dirpath, name), ROOT))
    return sorted(out)


_ENGINE_KEY: Optional[str] = None


def engine_key() -> str:
    """The engine half: the tree hash of everything that says what to measure.

    Computed once per process -- the runner asks for it twenty times and the
    walk is a few thousand files.
    """
    global _ENGINE_KEY
    if _ENGINE_KEY is None:
        digest = hashlib.sha256()
        for rel in _walk(ENGINE_PATHS):
            digest.update(rel.encode() + b"\0")
            _sha_file(os.path.join(ROOT, rel), digest)
        _ENGINE_KEY = digest.hexdigest()
    return _ENGINE_KEY


def key_for(module: str) -> Dict[str, str]:
    """The full three-part key for *module*."""
    return {"probe": probe_key(module),
            "fonts": fonts_key(),
            "engine": engine_key()}


def path_for(module: str) -> str:
    return os.path.join(CACHE_DIR, module + ".json")


def read(module: str) -> Optional[Dict[str, object]]:
    """The cached ``official_run()`` blob for *module*, or ``None``.

    ``None`` on every failure mode there is -- no file, a stale key, a
    truncated write, a cache from another tree.  A cache miss is never an
    error; it is a slower run.
    """
    path = path_for(module)
    if not os.path.exists(path):
        return None
    try:
        blob = json.loads(open(path, encoding="utf-8").read())
    except (OSError, ValueError):
        return None
    if not isinstance(blob, dict) or blob.get("key") != key_for(module):
        return None
    payload = blob.get("blob")
    if not isinstance(payload, dict) or "rows" not in payload:
        return None
    return payload


def write(module: str, blob: Dict[str, object]) -> None:
    """Store *blob* (a probe's ``official_run()`` return) under its key."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    record = {
        "note": ("CACHE, NOT AN AUTHORITY.  Written by tools/probe_cache.py "
                 "for tools/regenerate_evidence.py; gitignored.  Deleting "
                 "it changes no number, only the wall clock.  A key mismatch "
                 "is a miss, never a warning."),
        "module": module,
        "key": key_for(module),
        "blob": {"rows": blob.get("rows", []),
                 "domains": blob.get("domains", {})},
    }
    # NOT ``sort_keys``.  A row's keys come out of its probe in the probe's
    # own order, `tools/regenerate_evidence.py` writes them in that order, and
    # the tracked artifact is that file -- so a cache that re-ordered them
    # would make `--write` produce a semantically identical artifact with a
    # 748-row diff, depending on nothing but whether the cache was warm.
    # Found by the cold-versus-warm proof itself: the two runs were equal as
    # objects and differed byte for byte.
    tmp = path_for(module) + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=1)
    os.replace(tmp, path_for(module))


def clear(modules: Optional[Sequence[str]] = None) -> int:
    """Drop the cache (all of it, or just *modules*).  Returns files removed."""
    if not os.path.isdir(CACHE_DIR):
        return 0
    gone = 0
    for name in sorted(os.listdir(CACHE_DIR)):
        if not name.endswith(".json"):
            continue
        if modules is not None and name[:-5] not in modules:
            continue
        os.remove(os.path.join(CACHE_DIR, name))
        gone += 1
    return gone


def status() -> List[Tuple[str, str]]:
    """``(module, 'warm'|'cold')`` for every cache file present."""
    out: List[Tuple[str, str]] = []
    if not os.path.isdir(CACHE_DIR):
        return out
    for name in sorted(os.listdir(CACHE_DIR)):
        if name.endswith(".json"):
            module = name[:-5]
            out.append((module, "warm" if read(module) else "cold"))
    return out


if __name__ == "__main__":                                  # pragma: no cover
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--clear", action="store_true", help="drop every entry")
    ap.add_argument("--status", action="store_true", help="warm or cold, each")
    args = ap.parse_args()
    if args.clear:
        print(f"cleared {clear()} cache file(s) from {CACHE_DIR}")
    else:
        print(f"engine key {engine_key()[:16]}  fonts key {fonts_key()[:16]}")
        for module, state in status():
            print(f"  {state:5s} {module}")
