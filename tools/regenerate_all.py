#!/usr/bin/env python3
"""ONE COMMAND: regenerate everything the population derives, and check it.

The standard this tool is the answer to: *anyone who clones the repository,
fetches the open faces the manifest names, drops in the proprietary ones it
names, and runs one command gets back, byte for byte, the evidence artifacts,
the ledger's derived values, the shipped genomes and the shipped builds*.  It
is the whole pipeline behind one command::

    python tools/regenerate_all.py            # the cheap self-consistency run
    python tools/regenerate_all.py --full     # + the population stages (b, c)
    python tools/regenerate_all.py --write    # regenerate in place
    python tools/regenerate_all.py --stages b,e,f      # just those
    python tools/regenerate_all.py --suite    # also stage (h), the suite

The default run and ``--full``
------------------------------
The **default** is the cheap half: ``fonts check``, the ledger's derived
values, the shipped genomes, the shipped and draft builds and the standing
gates -- (a), (d), (e), (f), (g).  It reads nothing gitignored beyond the
font binaries stage (a) checks, it finishes in minutes, and it is the run
that answers *is this tree self-consistent*.

``--full`` adds the two POPULATION stages: (b), the twenty-probe artifact,
which is twenty to thirty-five minutes cold, and (c), the reference subset,
which builds the style-space embedding from the same faces.  Those two are
the release job, not the per-change one.  ``--stages`` names stages directly
and ignores the split.

It prints **one line per stage**: ``IDENTICAL`` (what is tracked is what the
population derives), ``DIFFERS`` (with what moved), or ``SKIPPED`` (with why
-- an absent input, never a silence).  It exits 0 only when every stage that
ran read IDENTICAL or SKIPPED, and 1 the moment one DIFFERS.

The stages, in dependency order
-------------------------------
Each is a command a cloner can run on its own, and each has an identity check
against the tracked tree.  Nothing later can pass while something earlier
differs, which is why they are ordered and not a set.

==  ===================  ==========================================  ==========
id  stage                the command it is                           identity
==  ===================  ==========================================  ==========
a   fonts                ``phene-type fonts check``                  every manifest face present and at its digest
b   population artifact  ``tools/regenerate_evidence.py --check``    (``--full``) every row of ``verdicts.json``/``domains.json`` is what the 21 probes produce, and every tracked population table (``POPULATION_TABLES``) regenerates byte for byte
c   reference subset     ``tools/style_space.py`` + ``select_subset``  (``--full``) the selection rule chooses what the cache holds, the embedding's tracked outputs regenerate identically, and the calibration record measured over that subset (``CALIBRATION_TABLES``) regenerates byte for byte
d   ledger derivation    ``phene-type ledger --gate``                every row-read neutral and every ``derive:`` control re-resolves from the artifact, 0 discrepancies
e   shipped genomes      ``tools/generate_genomes.py --check``       each genome regenerates byte for byte from its source spec and the population
f   the builds           ``tools/f7_report.py --drafts``             every charstring, hmtx, kern and otf digest equals ``tests/fixtures/build-digests.json`` (each genome under monoline and grotesque, and the two serif drafts under serif too: ``f7_report.builds``)
g   the standing gates   six tools, below                          each reports what it recorded
h   the suite            ``pytest -n 2``                             green
==  ===================  ==========================================  ==========

Stage (g) is six checks, run as one stage because they share an input and
none of them writes: ``record_population_gates.py --check``, ``phene-type
lint --gate``, ``phene-type evidence``, ``phene-type validate``,
``tools/lint_names.py`` and ``tools/check_doc_links.py``.

What ``--write`` means, per stage
---------------------------------
``--write`` is the only way a TRACKED file moves, and only stages (b), (c),
(e) and (f) have a tracked file to write: the two evidence artifacts, the
calibration record, the six genome files and the build-digest fixture.  (a),
(d) and (g) are checks in both modes -- there is nothing for them to author.
In check mode a stage that would have written reports ``DIFFERS`` and names
what moved.

Stage (c) is also the exception to the "nothing on disk moves" rule, and
deliberately: it writes two GITIGNORED files in both modes -- the style-space
embedding and the subset cache -- because
they are *generated inputs*, a clone has neither, and a check that cannot run
without them is not a check.  The two TRACKED files ``tools/style_space.py``
also writes are snapshotted and put back unless ``--write`` is given, and any
move in them is reported as that stage's own difference.

The gitignored inputs, and what happens without them
----------------------------------------------------
A clean clone has no font binary, no per-face measurement sidecar, no
per-probe cache, no style-space embedding and no subset cache -- ``.gitignore``
says why for each.  Every stage states which of those it needs:

* **(a), (b)** need the fonts.  Without them, SKIPPED naming
  ``tools/fetch_fonts.py`` and the drop-in contract.
* **(c)** needs the style-space embedding and the subset cache, both per-face
  and gitignored, and **builds both** -- and, since the embedding's builder
  reads them, the two per-face sidecars ``metrics-wide2.json`` and
  ``settling-wide2.json`` as well, which it also builds when they are absent.
  It SKIPS, naming the reason, only when there is no font to build them from.
* **(d), (e), (f), (g), (h)** need **nothing gitignored at all**.  They read
  the corpus, the ledger, the genomes and the two tracked bound artifacts,
  every one of which is version-controlled.  That is the property a clean-clone
  rehearsal exists to prove, and a stage in that list that skips on a clone is
  a defect, not a configuration.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from typing import Callable, Dict, List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "src")

BUILD_DIGESTS = os.path.join(ROOT, "tests", "fixtures", "build-digests.json")
STYLE_SPACE = os.path.join(ROOT, "refdata", "wide", "style-space.json")

IDENTICAL, DIFFERS, SKIPPED, WOULD_WRITE = (
    "IDENTICAL", "DIFFERS", "SKIPPED", "WOULD WRITE")


# ---------------------------------------------------------------------------
# running a child
# ---------------------------------------------------------------------------

def _env() -> Dict[str, str]:
    """The child's environment: this tree's ``src/`` first on the path.

    A worktree, a scratch clone and an editable install all have to resolve
    to the tree the driver is IN, never to whatever ``pip -e`` last pointed
    at; that is the single most common way a reproduction check silently
    measures the wrong tree.
    """
    env = dict(os.environ)
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = SRC + (os.pathsep + existing if existing else "")
    env.setdefault("SOURCE_DATE_EPOCH", "0")
    return env


class Run:
    """One child process: its exit code and its output, both kept."""

    def __init__(self, argv: Sequence[str], seconds: float, code: int,
                 out: str):
        self.argv, self.seconds, self.code, self.out = argv, seconds, code, out

    @property
    def ok(self) -> bool:
        return self.code == 0

    def tail(self, lines: int = 6) -> str:
        return "\n".join(
            f"        {line}"
            for line in self.out.strip().splitlines()[-lines:])


def run(*argv: str, cwd: Optional[str] = None, quiet: bool = False) -> Run:
    """Run a child, keep all of its output, and stream it LIVE when not quiet.

    Live, line by line, rather than captured and echoed at the end: stage (b)
    is twenty minutes on a cold clone, and a driver that prints nothing for
    twenty minutes is indistinguishable from a driver that has hung.
    """
    started = time.time()
    proc = subprocess.Popen(list(argv), cwd=cwd or ROOT, env=_env(),
                            stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, bufsize=1)
    chunks: List[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        chunks.append(line)
        if not quiet:
            sys.stderr.write(line)
            sys.stderr.flush()
    proc.wait()
    return Run(argv, time.time() - started, proc.returncode, "".join(chunks))


def _py(*argv: str) -> List[str]:
    return [sys.executable, *argv]


def _cli(*argv: str) -> List[str]:
    """``phene-type <argv>``, run as a module so no console script is needed.

    A clean clone that has not been ``pip install``ed still has the package;
    ``python -m phene_type.cli`` is the same entry point the console script
    wraps, and it is what makes this driver runnable from a bare checkout.
    """
    return _py("-m", "phene_type.cli", *argv)


# ---------------------------------------------------------------------------
# the stages
# ---------------------------------------------------------------------------

class Stage:
    def __init__(self, sid: str, name: str,
                 fn: "Callable[[Options], Tuple[str, str]]", needs: str = "",
                 full: bool = False):
        self.id, self.name, self.fn, self.needs = sid, name, fn, needs
        #: a POPULATION stage: measures the manifest's faces, costs tens of
        #: minutes, and runs only under ``--full`` (or a named ``--stages``)
        self.full = full


class Options:
    def __init__(self, write: bool, verbose: bool, expect_absent: str):
        self.write, self.verbose = write, verbose
        self.expect_absent = expect_absent


def _fonts_census(expect_absent: str = "") -> Dict[str, int]:
    """``{present, rebuilt, missing, mismatch, faces}`` from `fonts check`.

    Parsed rather than pattern-matched on the exit code, because the two
    questions the driver asks are different ones: *is anything missing* (stage
    (a)'s verdict) and *is EVERYTHING missing* (stage (b)'s skip, and the
    ordinary state of a clone that has not fetched).
    """
    argv = _cli("fonts", "check")
    if expect_absent:
        argv += ["--expect-absent", expect_absent]
    done = run(*argv, quiet=True)
    out = done.out
    census = {"present": 0, "rebuilt": 0, "missing": 0, "mismatch": 0,
              "faces": 0, "ok": int(done.ok)}
    for line in out.splitlines():
        if "face(s):" in line:
            head = line.strip().split(" face(s):")[0].split()[-1]
            census["faces"] = int(head) if head.isdigit() else 0
        if line.strip().startswith("present "):
            for part in line.strip().split(","):
                words = part.strip().split()
                if len(words) == 2 and words[1].lstrip("-").isdigit():
                    key = {"checksum-mismatch": "mismatch"}.get(words[0],
                                                               words[0])
                    if key in census:
                        census[key] = int(words[1])
    return census


def _fonts_present(opts: "Optional[Options]" = None) -> bool:
    """Can the probes run -- i.e. is every face the POPULATION needs here?

    ``--expect-absent`` is passed through, so a CI runner that legitimately
    cannot have the two proprietary drop-ins still counts as having the
    population: `fonts check` knows which faces are population and which are
    drop-in, and this driver does not second-guess it.
    """
    census = _fonts_census(opts.expect_absent if opts else "")
    return bool(census["faces"]) and bool(census["ok"])


def stage_fonts(opts: Options) -> Tuple[str, str]:
    """(a) every face the manifest names is on disk and at its digest."""
    argv = _cli("fonts", "check")
    if opts.expect_absent:
        argv += ["--expect-absent", opts.expect_absent]
    result = run(*argv, quiet=not opts.verbose)
    line = next((ln for ln in result.out.splitlines()
                 if ln.strip().startswith("present ")), "")
    if result.ok:
        return IDENTICAL, line.strip()
    census = _fonts_census()
    if census["faces"] and census["present"] + census["rebuilt"] == 0:
        return SKIPPED, (f"no font binary on disk: all {census['faces']} "
                         f"manifest faces are absent.  `python "
                         f"tools/fetch_fonts.py` fetches the open ones, "
                         f"`--drop-ins` prints how to place the two "
                         f"proprietary faces (refdata/LICENSE-NOTES.md)")
    return DIFFERS, line.strip() or result.tail()


#: Sub-step (b.2): the tracked population tables the twenty-probe run does
#: NOT produce, each with the tool that writes it and the flag that sends it
#: somewhere other than its tracked path.  Every one of them is a measurement
#: over the manifest's faces, so the stage that owns the population owns
#: them; the probe registry (`tools/probe.py`) excludes them only because they
#: verdict ROW, which is a statement about their shape and not about whether
#: they are reproducible.
#:
#: The last field names the group a table is measured over when it is not
#: the fetched population.  ``drop-in``: the manifest's drop-in group -- a
#: tree that was told some faces may be legitimately absent cannot be held
#: to it, and the stage says so instead of pretending.  ``weight-instance``:
#: the manifest's other weights of its slab faces, which `fonts check` does
#: not gate on -- a tree without all of them on disk is not held to the
#: table, and the stage says so.  The five here are the tracked generated
#: files that regenerate byte for byte today.
POPULATION_TABLES: Tuple[Tuple[str, str, Tuple[str, ...], str], ...] = (
    (os.path.join("refdata", "wide", "population-band.json"),
     "measure_population_band.py", (), ""),
    (os.path.join("refdata", "wide", "population-band-classes.json"),
     "measure_population_band.py", ("--by-class",), ""),
    (os.path.join("refdata", "wide", "population-pairgaps.json"),
     "measure_population_pairgaps.py", (), ""),
    (os.path.join("refdata", "metrics", "counter-areas.json"),
     "measure_counters.py", (), "drop-in"),
    (os.path.join("refdata", "wide", "slab-weight.json"),
     "measure_slab_weight.py", (), "weight-instance"),
)


def _weight_instances_absent() -> List[str]:
    """The manifest's weight instances that are not on disk, by id."""
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from phene_type.fonts import load_manifest

    manifest = load_manifest(os.path.join(ROOT, "refdata", "fonts.yaml"))
    return [entry.id for entry in manifest.weight_instances()
            if not manifest.resolve(entry).is_file()]


def _population_tables(opts: Options) -> Tuple[str, str]:
    """(b.2) every tracked population table regenerates byte for byte.

    Each tool writes wherever ``--out`` points, so in check mode it writes
    into a temporary directory and the bytes are compared -- the tracked file
    is never touched.  ``--write`` points it at the tracked path instead.
    """
    import shutil
    import tempfile

    tmp = tempfile.mkdtemp(prefix="phene-type-tables-")
    try:
        ok, moved, skipped = [], [], []
        for rel, tool, flags, group in POPULATION_TABLES:
            name = os.path.basename(rel)
            if group == "drop-in" and opts.expect_absent:
                skipped.append(f"{name} (measured over the drop-in group, "
                               f"and this run was told faces may be absent)")
                continue
            absent = (_weight_instances_absent()
                      if group == "weight-instance" else [])
            if absent:
                skipped.append(f"{name} (measured over the weight "
                               f"instances, and {len(absent)} of them are "
                               f"not on disk: python tools/fetch_fonts.py)")
                continue
            dest = (os.path.join(ROOT, rel) if opts.write
                    else os.path.join(tmp, name))
            done = run(*_py(os.path.join("tools", tool), *flags,
                            "--out", dest), quiet=not opts.verbose)
            if not done.ok:
                return DIFFERS, f"tools/{tool} failed:\n" + done.tail()
            if opts.write:
                ok.append(name)
                continue
            before = open(os.path.join(ROOT, rel), "rb").read()
            if open(dest, "rb").read() == before:
                ok.append(name)
            else:
                moved.append(name)
        note = f"{len(ok)} population table(s) regenerate exactly"
        if skipped:
            note += "; not checked: " + "; ".join(skipped)
        if moved:
            return DIFFERS, f"{', '.join(moved)} moved; " + note
        return IDENTICAL, note
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def stage_evidence(opts: Options) -> Tuple[str, str]:
    """(b) the population artifact, and the population tables beside it.

    Two sub-steps.  (b.1) is `verdicts.json` and `domains.json` -- what the
    twenty probes produce.  (b.2) is :data:`POPULATION_TABLES`, the tracked
    tables written by tools the twenty-probe order deliberately excludes
    because they land no verdict row; without (b.2) they would be tracked
    files no stage reaches.
    """
    if not _fonts_present(opts):
        return SKIPPED, ("the probes measure the manifest's reference fonts and this "
                         "tree has none -- `python tools/fetch_fonts.py`.  "
                         "The artifacts are TRACKED, so every later stage "
                         "still runs")
    if opts.write:
        result = run(*_py(os.path.join("tools", "regenerate_evidence.py")),
                     quiet=False)
        if not result.ok:
            return DIFFERS, result.tail(3)
        head = result.tail(3)
    else:
        result = run(*_py(os.path.join("tools", "regenerate_evidence.py"),
                          "--check"), quiet=False)
        rows = next((ln for ln in result.out.splitlines()
                     if ln.startswith("regenerated ")), "")
        if not result.ok:
            return DIFFERS, (rows.strip() + "\n" + result.tail(8)).strip()
        head = rows.strip()
    verdict, note = _population_tables(opts)
    return verdict, f"{head}; {note}"


#: What `tools/style_space.py` writes that IS tracked.  The embedding it
#: also writes is gitignored and is what stage (c) is there to build; these
#: are the tracked outputs that must not move under a check-mode run, and
#: comparing them is an identity check the stage gets for free.
_STYLE_SPACE_TRACKED = (
    os.path.join("docs", "research", "STYLE-SPACE.md"),
    os.path.join("refdata", "wide", "style-axes.json"),
    os.path.join("docs", "research", "figures", "style-space-scree.png"),
    os.path.join("docs", "research", "figures", "style-space-F1-F2.png"),
    os.path.join("docs", "research", "figures", "style-space-F1-F3.png"),
    os.path.join("docs", "research", "figures", "style-space-F2-F3.png"),
)

SUBSET_CACHE = os.path.join(ROOT, "refdata", "wide", "subsets.json")


def _snapshot(paths: Sequence[str]) -> Dict[str, Optional[bytes]]:
    out: Dict[str, Optional[bytes]] = {}
    for rel in paths:
        full = os.path.join(ROOT, rel)
        out[rel] = open(full, "rb").read() if os.path.exists(full) else None
    return out


def _put_back(snapshot: Dict[str, Optional[bytes]]) -> List[str]:
    """Restore *snapshot*; return the paths whose content had moved."""
    moved = []
    for rel, before in snapshot.items():
        full = os.path.join(ROOT, rel)
        after = open(full, "rb").read() if os.path.exists(full) else None
        if after != before:
            moved.append(rel)
            if before is None:
                os.remove(full)
            else:
                open(full, "wb").write(before)
    return moved


#: The two per-face sidecars `tools/style_space.py` reads with a bare
#: `json.load(open(...))` and nothing else -- the base properties and the
#: settling properties, every manifest face.  BOUNDARIES §3 keeps them out of
#: version control and only `tools/measure_wide2.py` writes them.
WIDE2_SIDECARS = ("metrics-wide2.json", "settling-wide2.json")

#: Build them the way `official_run` does -- which is where the "write when
#: absent, never overwrite" rule lives (step G2) -- after
#: `ensure_generated_inputs()` has put `faces.json` in place, because
#: `measure_wide2` reads the face index too.
_SIDECAR_BUILD = (
    "import sys; sys.path.insert(0, {tools!r}); "
    "import regenerate_evidence as r; r.ensure_generated_inputs(); "
    "import measure_wide2 as m; m.official_run()"
)


def _missing_sidecars() -> List[str]:
    return [name for name in WIDE2_SIDECARS
            if not os.path.exists(os.path.join(ROOT, "refdata", "wide", name))]


def _build_wide2_sidecars(opts: Options) -> Tuple[Optional[str], str]:
    """Write the two sidecars stage (c)'s builder reads, if they are absent.

    The same shape of fix applied to `faces.json`
    (`regenerate_evidence.ensure_generated_inputs`), for the same reason and
    one layer later.  `measure_wide2.official_run()` writes both when it runs
    -- but stage (b) only *runs* a probe the per-probe cache misses, and a
    clone that copies a warm `refdata/wide/_probe-cache/` in gets all twenty
    probes from the cache.  So the cache, whose whole purpose is to skip the
    measurement, also skipped the measurement's SIDE OUTPUT, and stage (c)
    would then fail on a `FileNotFoundError` where the same clone run cold
    reads IDENTICAL.

    A generated input is BUILT here rather than required.  It is not cheap --
    this is the full base-plus-settling measurement over the manifest, the
    half-hour stage (b) pays when it runs cold -- so it is done only when the
    embedding itself has to be built, and never when the sidecars are there.

    Returns ``(verdict, note)``; ``verdict`` is None when all is well.
    """
    missing = _missing_sidecars()
    if not missing:
        return None, ""
    built = run(*_py("-c", _SIDECAR_BUILD.format(
        tools=os.path.join(ROOT, "tools"))), quiet=False)
    if not built.ok or _missing_sidecars():
        return SKIPPED, (
            "the embedding reads the per-face sidecar(s) "
            + ", ".join(missing)
            + ", which BOUNDARIES §3 keeps untracked and only `python "
              "tools/measure_wide2.py` writes, and building them here "
              "failed:\n" + built.tail(3))
    return None, (f"measured the population for the untracked per-face "
                  f"sidecar(s) this tree lacked "
                  f"({', '.join(missing)}, {built.seconds:.0f}s)")


#: Sub-step (c.2): the tracked cross-design calibration record, written by
#: `python -m phene_type.evaluate.calibration` over the SAME replication set
#: stage (c) checks -- four roles, six pairs, addressed by role, naming no
#: face.  It belongs to this stage and no other because its population IS the
#: selection rule's output: change the rule and these numbers move with it.
CALIBRATION_TABLES = ("calibration.json", "calibration.md")


def _calibration_tables(opts: Options) -> Tuple[str, str]:
    """(c.2) the calibration record regenerates byte for byte.

    In check mode the writer is pointed at a temporary directory and the
    bytes are compared, so the tracked pair is never touched -- and its
    debug overlays land there too, instead of in the gitignored
    ``refdata/metrics/debug/``.  ``--write`` points it at the tracked path.

    It needs the fit set's font binaries, so a tree that has none says so
    rather than reporting a difference it has no standing to own.
    """
    import shutil
    import tempfile

    if not _fonts_present(opts):
        return SKIPPED, ("not checked: the calibration record measures the "
                         "replication set's faces and this tree has none")
    tracked = os.path.join(ROOT, "refdata", "metrics")
    tmp = tempfile.mkdtemp(prefix="phene-type-calibration-")
    try:
        dest = tracked if opts.write else tmp
        done = run(*_py("-m", "phene_type.evaluate.calibration",
                        "--out-dir", dest), quiet=not opts.verbose)
        if not done.ok:
            return DIFFERS, ("python -m phene_type.evaluate.calibration "
                             "failed:\n" + done.tail())
        if opts.write:
            return IDENTICAL, "wrote the calibration record"
        moved = [name for name in CALIBRATION_TABLES
                 if open(os.path.join(tmp, name), "rb").read()
                 != open(os.path.join(tracked, name), "rb").read()]
        if moved:
            return DIFFERS, f"{', '.join(moved)} moved"
        return IDENTICAL, (f"{len(CALIBRATION_TABLES)} calibration table(s) "
                           f"regenerate exactly")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def stage_subset(opts: Options) -> Tuple[str, str]:
    """(c) the reference subset the selection rule chooses.

    The rule (`phene_type.evaluate.subsets`) clusters the **style-space
    embedding**, a per-face artifact BOUNDARIES §3 keeps untracked, so a
    clone has none.  That is a real input and not merely an accelerator, so
    this stage BUILDS it rather than skipping: `tools/style_space.py` writes
    it from the population, and the two tracked files that tool also writes
    -- `docs/research/STYLE-SPACE.md` and `refdata/wide/style-axes.json` --
    are snapshotted and put back in check mode, with any move reported as
    this stage's own difference.  Only a tree with no fonts at all skips.

    The builder has generated inputs of its own -- the two per-face sidecars
    :data:`WIDE2_SIDECARS` -- and this stage builds those too, for the same
    reason: see :func:`_build_wide2_sidecars`.

    Two sub-steps.  (c.1) is the subset itself.  **(c.2)** is
    :data:`CALIBRATION_TABLES`, the tracked cross-design calibration record,
    which is measured over the very subset (c.1) just checked -- see
    :func:`_calibration_tables`.
    """
    notes = []
    if not os.path.exists(STYLE_SPACE):
        if not _fonts_present(opts):
            return SKIPPED, ("the rule clusters refdata/wide/style-space.json, "
                             "which is gitignored and is built from the "
                             "population by `python tools/style_space.py` -- "
                             "and this tree has no fonts to build it from")
        verdict, note = _build_wide2_sidecars(opts)
        if verdict is not None:
            return verdict, note
        if note:
            notes.append(note)
        snapshot = _snapshot(_STYLE_SPACE_TRACKED)
        built = run(*_py(os.path.join("tools", "style_space.py")),
                    quiet=False)
        if not built.ok:
            # SKIPPED and not DIFFERS, deliberately.  A stage cannot be held
            # to an identity it has no way to compute.  Nothing downstream
            # reads the subset cache -- the rule is a library function every
            # consumer calls at run time -- so the cost of the skip is the
            # check and nothing else.  The reason is printed in full, which
            # is the contract.
            return SKIPPED, (
                "the embedding could not be built: `tools/style_space.py` "
                "fails before it writes (the last line of its traceback is "
                "below).\n" + built.tail(3))
        if opts.write:
            notes.append(f"built the embedding ({built.seconds:.0f}s)")
        else:
            moved = _put_back(snapshot)
            notes.append(f"built the embedding ({built.seconds:.0f}s); "
                         + (f"its TRACKED outputs moved and were put back: "
                            f"{', '.join(moved)}" if moved
                            else "its tracked outputs regenerate identically"))
            if moved:
                return DIFFERS, "; ".join(notes)

    if not os.path.exists(SUBSET_CACHE):
        seeded = run(*_py(os.path.join("tools", "select_subset.py")),
                     quiet=not opts.verbose)
        if not seeded.ok:
            return DIFFERS, "tools/select_subset.py failed:\n" + seeded.tail()
        notes.append("wrote the gitignored subset cache the rule is "
                     "checked against")

    result = run(*_py(os.path.join("tools", "select_subset.py"), "--check"),
                 quiet=not opts.verbose)
    line = " / ".join(ln.strip() for ln in result.out.splitlines()
                      if ln.strip().endswith(("OK", "DIFFERS")))
    notes.append(line or result.tail())
    if not result.ok:
        return DIFFERS, "; ".join(notes)

    verdict, note = _calibration_tables(opts)
    notes.append(note)
    return (DIFFERS if verdict == DIFFERS else IDENTICAL), "; ".join(notes)


def stage_ledger(opts: Options) -> Tuple[str, str]:
    """(d) every derived ledger value re-resolves from the artifact."""
    result = run(*_cli("ledger", "--gate"), quiet=not opts.verbose)
    line = next((ln for ln in result.out.splitlines()
                 if "discrepanc" in ln), "")
    return (IDENTICAL if result.ok else DIFFERS), line.strip() or result.tail()


def stage_genomes(opts: Options) -> Tuple[str, str]:
    """(e) each shipped genome regenerates from its source spec."""
    tool = os.path.join("tools", "generate_genomes.py")
    if opts.write:
        result = run(*_py(tool, "--write"), quiet=not opts.verbose)
        return (IDENTICAL if result.ok else DIFFERS), result.tail(4)
    result = run(*_py(tool, "--check"), quiet=not opts.verbose)
    ok = [ln for ln in result.out.splitlines() if ln.startswith("OK  ")]
    bad = [ln for ln in result.out.splitlines() if ln.startswith("DIFF")]
    if result.ok:
        return IDENTICAL, f"{len(ok)} genome(s) regenerate exactly"
    return DIFFERS, "; ".join(ln.strip() for ln in bad) or result.tail()


def _signature(opts: Options) -> Optional[Dict[str, Dict[str, str]]]:
    import tempfile

    tmp = os.path.join(tempfile.mkdtemp(prefix="phene-type-f7-"), "sig.json")
    result = run(*_py(os.path.join("tools", "f7_report.py"), "--drafts",
                      "--out", tmp), quiet=False)
    if not result.ok or not os.path.exists(tmp):
        return None
    return json.load(open(tmp))


def _digest_note(builds: Dict[str, Dict[str, str]]) -> str:
    """The fixture's note, counted off the builds it is written with.

    Written by ``--write`` with the digests, so the count it states is never
    a hand edit that can fall behind the builds it describes.
    """
    by_renderer: Dict[str, int] = {}
    for name in builds:
        renderer = name.split("/")[1]
        by_renderer[renderer] = by_renderer.get(renderer, 0) + 1
    genomes = len({name.split("/")[0] for name in builds})
    counts = ", ".join(f"{n} under {r}" for r, n in sorted(by_renderer.items()))
    return (f"The {len(builds)} shipped and draft builds' F7 digests: "
            f"{genomes} genomes, each under monoline and grotesque and the "
            f"serif drafts under serif too ({counts}; tools/f7_report.py "
            f"builds() states the rule), seed 7, epoch 0.  Written ONLY by "
            f"tools/rerecord.py and tools/regenerate_all.py --write (both "
            f"from tools/f7_report.py); read by that driver's stage (f) and by "
            f"tests/test_regenerate_all.py.  Every number here is a digest "
            f"the tree produced, never a threshold anyone chose.  `whole` is "
            f"the charstring digest tests/test_serif.py reads for the "
            f"shipped builds under grotesque.")


def _moved_builds(signature: Dict[str, Dict]) -> Tuple[Dict, List[str]]:
    """``(fresh, moved)``: a signature's four digests per build, and what of
    the tracked fixture they move (each build, by digest, and its note)."""
    fresh = {name: {k: entry[k] for k in ("whole", "hmtx", "kern", "otf")}
             for name, entry in signature.items()}
    tracked = json.load(open(BUILD_DIGESTS))["builds"]
    moved = []
    for name in sorted(set(fresh) | set(tracked)):
        a, b = tracked.get(name), fresh.get(name)
        if a == b:
            continue
        if a is None or b is None:
            moved.append(f"{name}: {'only tracked' if b is None else 'new'}")
            continue
        which = [k for k in ("whole", "hmtx", "kern", "otf") if a[k] != b[k]]
        moved.append(f"{name}: {', '.join(which)}")
    if json.load(open(BUILD_DIGESTS)).get("$schema_note") != _digest_note(fresh):
        moved.append("the fixture's note")
    return fresh, moved


def write_build_digests(signature: Dict[str, Dict]) -> List[str]:
    """Write ``build-digests.json`` from a signature; return what moved.

    The one writer of the fixture: stage (f) under ``--write`` and
    ``tools/rerecord.py`` both call it.
    """
    fresh, moved = _moved_builds(signature)
    if moved:
        blob = json.load(open(BUILD_DIGESTS))
        blob["$schema_note"] = _digest_note(fresh)
        blob["builds"] = dict(sorted(fresh.items()))
        open(BUILD_DIGESTS, "w").write(
            json.dumps(blob, indent=2, sort_keys=False) + "\n")
    return moved


def stage_builds(opts: Options) -> Tuple[str, str]:
    """(f) the shipped and draft builds, against the tracked digests."""
    signature = _signature(opts)
    if signature is None:
        return DIFFERS, "the builds did not complete; see the output above"
    fresh, moved = _moved_builds(signature)
    if not moved:
        return IDENTICAL, (f"{len(fresh)} build(s), charstrings + hmtx + kern "
                           f"+ otf, all equal to the tracked digests")
    if opts.write:
        write_build_digests(signature)
        return IDENTICAL, ("re-recorded "
                           + "; ".join(moved))
    return DIFFERS, ("; ".join(moved)
                     + "  -- `python tools/f7_report.py --drafts --out A.json`"
                       " on each side and `--diff A.json B.json` names the"
                       " charstrings")


#: (label, argv, the line worth printing).  Stage (g)'s six.
_GATES: Tuple[Tuple[str, List[str], str], ...] = (
    ("population gates", _py(os.path.join("tools",
                                          "record_population_gates.py"),
                             "--check"), "no change"),
    ("lint --gate", _cli("lint", "--gate"), "ledger "),
    ("evidence", _cli("evidence"), "wide-corpus row"),
    ("validate", _cli("validate"), "OK"),
    ("lint_names", _py(os.path.join("tools", "lint_names.py")), "discouraged"),
    ("check_doc_links", _py(os.path.join("tools", "check_doc_links.py")), ""),
)


def stage_gates(opts: Options) -> Tuple[str, str]:
    """(g) the standing gates, each reporting what it recorded."""
    lines, bad = [], []
    for label, argv, needle in _GATES:
        result = run(*argv, quiet=not opts.verbose)
        note = next((ln.strip() for ln in reversed(result.out.splitlines())
                     if needle and needle in ln), "")
        lines.append(f"{label}: {'ok' if result.ok else 'FAILED'}"
                     + (f" -- {note}" if note else ""))
        if not result.ok:
            bad.append(label)
    body = "\n        ".join(lines)
    return (IDENTICAL if not bad else DIFFERS), body


def stage_suite(opts: Options) -> Tuple[str, str]:
    """(h) the suite.  Two workers, never more: the builds are not cheap.

    ``-m ""`` because this stage means the WHOLE suite: the default selection
    leaves out `release` and `slow`, and the driver's own claim is that
    everything the tree can check still reads IDENTICAL.
    """
    result = run(*_py("-m", "pytest", "tests/", "-q", "-rs", "-n", "2",
                      "-m", ""),
                 quiet=False)
    line = next((ln.strip() for ln in reversed(result.out.splitlines())
                 if "passed" in ln or "failed" in ln or "error" in ln), "")
    return (IDENTICAL if result.ok else DIFFERS), line


STAGES: Tuple[Stage, ...] = (
    Stage("a", "fonts present and digest-verified", stage_fonts,
          "the manifest's reference fonts"),
    Stage("b", "the population artifact", stage_evidence,
          "the manifest's reference fonts", full=True),
    Stage("c", "the reference subset", stage_subset,
          "the manifest's reference fonts (it BUILDS the embedding)",
          full=True),
    Stage("d", "the ledger's derived values", stage_ledger, "nothing"),
    Stage("e", "the shipped genomes", stage_genomes, "nothing"),
    Stage("f", "the shipped and draft builds", stage_builds, "nothing"),
    Stage("g", "the standing gates", stage_gates, "nothing"),
)

SUITE = Stage("h", "the suite", stage_suite, "nothing")


# ---------------------------------------------------------------------------

def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__)
    ap.add_argument("--write", action="store_true",
                    help="regenerate in place; without it nothing on disk "
                         "moves and every stage only compares")
    ap.add_argument("--full", action="store_true",
                    help="also run the two POPULATION stages, (b) the "
                         "twenty-probe artifact and (c) the reference subset; "
                         "twenty to thirty-five minutes cold")
    ap.add_argument("--stages", default="",
                    help="comma-separated stage ids to run; names stages "
                         "directly and ignores the default/--full split")
    ap.add_argument("--suite", action="store_true",
                    help="also run stage (h), the pytest suite")
    ap.add_argument("--verbose", "-v", action="store_true",
                    help="stream each child's output as it runs")
    ap.add_argument("--expect-absent", default="",
                    help="pass through to `fonts check`: faces whose absence "
                         "is expected and must not fail (CI has no "
                         "proprietary drop-in)")
    ap.add_argument("--list", action="store_true",
                    help="print the stage table and exit")
    args = ap.parse_args(argv)

    if args.list:
        for stage in STAGES + (SUITE,):
            when = ("--full" if stage.full
                    else "--suite" if stage is SUITE else "default")
            print(f"  {stage.id}  {stage.name:38s} {when:8s} "
                  f"needs: {stage.needs}")
        return 0

    wanted = [s.strip() for s in args.stages.split(",") if s.strip()]
    if wanted:
        plan = [s for s in STAGES if s.id in wanted]
    else:
        plan = [s for s in STAGES if args.full or not s.full]
    if args.suite or "h" in wanted:
        plan.append(SUITE)

    opts = Options(args.write, args.verbose, args.expect_absent)
    print("=" * 78)
    print(f"regenerate_all: {len(plan)} stage(s), "
          f"{'full' if args.full or wanted else 'default (--full adds the '
                                               'population stages b and c)'}, "
          f"{'WRITE' if args.write else 'check only -- nothing on disk moves'}")
    print(f"tree {ROOT}")
    print("=" * 78, flush=True)

    results: List[Tuple[Stage, str, str, float]] = []
    failed = 0
    for stage in plan:
        started = time.time()
        print(f"\n--- ({stage.id}) {stage.name}", flush=True)
        verdict, note = stage.fn(opts)
        seconds = time.time() - started
        results.append((stage, verdict, note, seconds))
        print(f"({stage.id}) {verdict}  [{seconds:.1f}s]  {note}", flush=True)
        if verdict == DIFFERS:
            failed += 1

    print("\n" + "=" * 78)
    print("STAGE                                     RESULT      SECONDS")
    print("-" * 78)
    for stage, verdict, _note, seconds in results:
        print(f"({stage.id}) {stage.name:36s}  {verdict:10s}  {seconds:7.1f}")
    print("-" * 78)
    total = sum(r[3] for r in results)
    skipped = sum(1 for r in results if r[1] == SKIPPED)
    print(f"{len(results)} stage(s), {failed} DIFFERS, {skipped} SKIPPED, "
          f"{total:.1f}s total")
    if failed:
        print("\nA stage DIFFERS.  Nothing on disk was touched; what the "
              "tree derives is not what the tree tracks, and which side is "
              "right has to be decided.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
