#!/usr/bin/env python3
"""The probe base: everything every measurement probe does the same way.

A **probe** measures one question over the reference population and lands its
answer as rows in ``refdata/wide/verdicts.json``.  Every probe needs the same
six things: the ``sys.path`` bootstrap, the per-face loop over the manifest's
population, the ``analyze_wide.analyse`` call that turns per-face readings into
rows, the ``official_run()`` the evidence runner calls, the ``--check``
reproduction guard against ``tools/replication.py``, and a ``main()`` that
writes a gitignored JSON sidecar.  That scaffolding lives here once.

What a probe declares
---------------------
::

    import probe

    class Taper(probe.Probe):
        module  = "measure_taper"        # its own module name
        batch   = "20-taper"             # the stamp its rows carry
        out     = "taper.json"           # the sidecar, under refdata/wide/
        landed  = NEW_ROWS               # the measures it means to land
        method  = METHOD                 # free-form, published in the sidecar
        domains = DOMAINS                # measure -> typing, one per landed row
        expected = EXPECTED              # the reproduction guard's table

        def measure_face(self, profile):
            return {...}                 # {measure: value} for ONE face

    PROBE = Taper()
    probe.expose(PROBE, globals())

:meth:`Probe.measure_face` is the whole contract.  Everything else has a
default: :meth:`Probe.official_run` sweeps the population, analyses, stamps
and returns the blob; :meth:`Probe.check` reproduces ``expected`` over the
replication set; :meth:`Probe.main` gives ``--check``, ``--out`` and the JSON
write.  A probe overrides any of them when its own shape needs it, and a
probe whose run does not fit at all overrides ``official_run`` entirely --
the escape hatch, which costs it nothing but the default.

The registry
------------
:data:`PROBES` is the order ``tools/regenerate_evidence.py`` runs them in.
**The order matters only for reproducibility, not for meaning**: rows are
written sorted by measure, every row carries its ``batch`` stamp, and no
row's position says anything.

The path bootstrap
------------------
Importing this module puts ``tools/``, the repo root and ``src/`` on
``sys.path``, so a probe's first line can be ``import probe`` rather than a
``sys.path.insert`` pair of its own.  ``import probe``
itself resolves because Python puts a script's own directory first, and
because the evidence runner puts ``tools/`` there before importing anything.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
from typing import (Any, Callable, Dict, List, NamedTuple, Optional, Sequence,
                    Tuple)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _candidate in (os.path.join(ROOT, "src"), ROOT, HERE):
    if _candidate not in sys.path:
        sys.path.insert(0, _candidate)

REFDATA = os.path.join(ROOT, "refdata")
WIDE = os.path.join(REFDATA, "wide")

import numpy as np                                             # noqa: E402
import analyze_wide                                            # noqa: E402
import replication                                             # noqa: E402


# ---------------------------------------------------------------------------
# the population
# ---------------------------------------------------------------------------

def bound_population() -> List[Tuple[str, str, str, Optional[str]]]:
    """``(label, class, path, ttc family)`` for the wide2 population.

    Membership is ``refdata/fonts.yaml``'s ``population`` role, read once.
    Re-deriving it from ``metrics-wide2.json``'s own filter would narrow it to
    whatever is on disk, so an incomplete tree would produce a row that said
    ``n 72`` about fewer faces; :func:`phene_type.fonts.population_faces`
    raises instead, naming every face the tree is short of.
    """
    from phene_type.fonts import population_faces

    return [(key, klass, str(path), family)
            for key, klass, path, family in population_faces()]


class Sweep(NamedTuple):
    """What one pass over the population produced."""

    measures: Dict[str, Dict[str, Any]]
    classes: Dict[str, str]
    failures: Dict[str, List[str]]

    def __len__(self) -> int:                       # "{len(sweep)} face(s)"
        return len(self.measures)


#: How :meth:`Probe.analyse` decides which of a face's readings reach the bar.
#:
#: ``"landed"``  keep the keys in ``landed``, whatever their type.
#: ``"number"``  keep those, and only where the value is a number.
#: ``"finite"``  keep those, and only where the number is finite.
#: ``"all"``     the reading dict is already the flat row; keep it whole.
KEEPS = ("landed", "number", "finite", "all")


# ---------------------------------------------------------------------------
# what a probe says about its own population, once
# ---------------------------------------------------------------------------

#: A probe whose rows are over the whole population and whose own guards skip
#: the faces that do not draw its feature.
POPULATION_NOTE = (
    "landed rows are over the 72-face wide2 text-face population "
    "(measure_wide2.py's population filter), minus the faces this probe's own "
    "guards skip")

#: ... and whose ``pre_registered`` table is the replication set's columns.
REPLICATION_NOTE = (
    POPULATION_NOTE
    + "; `pre_registered` is over the replication set -- one representative "
      "per style class, resolved BY ROLE from the population's own selection "
      "rule and recomputed at run time (tools/replication.py)")

#: ... and whose guard is the replication set alone, with no reference table.
LEDGER_NOTE = (
    "every landed row is over the 72-face wide2 text-face population, which "
    "is the population refdata/wide/verdicts.json states and the evidence "
    "checker binds; the replication set is the subset the population's own "
    "selection rule chooses, one medoid per style class, addressed by role, "
    "and is the reproduction guard's whole population")


def ours_note(seed: int, builds: Sequence[Tuple[str, str, str]],
              root: str = ROOT) -> str:
    """The tail a probe adds when it also reads OUR OWN builds."""
    return (f", plus our own builds (seed {seed}: "
            + ", ".join(f"{name} = --renderer {renderer} "
                        f"{os.path.relpath(genome, root)}"
                        for name, renderer, genome in builds) + ")")


# ---------------------------------------------------------------------------
# the base
# ---------------------------------------------------------------------------

class Probe:
    """One measurement round over the reference population."""

    #: this probe's own module name, e.g. ``"measure_taper"``
    module: str = ""
    #: the ``batch`` stamp its rows carry; ``None`` leaves them unstamped
    batch: Optional[str] = None
    #: the ``corpus`` stamp its rows carry
    corpus: str = "wide2"
    #: the gitignored sidecar's basename under ``refdata/wide/``
    out: Optional[str] = None
    #: the measures this probe means to land, in the order it reports them
    landed: Tuple[str, ...] = ()
    #: which of a face's readings reach ``analyze_wide`` -- see :data:`KEEPS`
    keep: str = "finite"
    #: ``"measure"`` sorts landed rows by name, ``"landed"`` by declaration
    order: str = "measure"
    #: extra keyword arguments for ``analyze_wide.analyse`` (the population bar)
    analyse_kw: Dict[str, Any] = {}
    #: ``{measure: what the subset is}`` for rows measured over a SUBSET of
    #: the population: each lands under the bar with ``min_n_frac`` dropped
    #: and carries a ``SUBSET-POPULATION`` flag saying so.
    subset: Dict[str, str] = {}
    #: drop ``argmin`` / ``argmax`` from every landed row.  Those two fields
    #: are the LABELS of the faces at a row's extremes, and no face name may
    #: stand in a landed row (``tests/test_face_names.py``); nothing reads
    #: them, because the row's own ``min`` and ``max`` are the numbers.
    no_face_names: bool = False
    #: published in the sidecar, free-form; ``None`` omits the key
    method: Any = None
    #: ``{measure: typing}``, one entry per landed row.  The evidence runner
    #: requires an entry for every row a probe produces.
    domains: Dict[str, Dict[str, Any]] = {}
    #: the reproduction guard's table, ``{measure: {role: value}}``
    expected: Any = None
    #: decimal places ``check()`` rounds a live reading to
    places: int = 4
    #: what this round was, one sentence; published in the sidecar
    round_note: Optional[str] = None
    #: what population the rows are over; published in the sidecar
    population_note: Optional[str] = (
        "every row is over the wide2 text-face population "
        "(refdata/fonts.yaml's `population` role), minus any face this "
        "probe's own guards skip")
    #: ``json.dump(..., sort_keys=)`` for the sidecar
    sort_keys: bool = True

    # -- the contract -------------------------------------------------------

    def measure_face(self, profile) -> Dict[str, Any]:
        """One face's readings, ``{measure: value}``.  The whole contract."""
        raise NotImplementedError(f"{type(self).__name__}.measure_face")

    # -- the population pass ------------------------------------------------

    def population(self) -> Sequence[Tuple[str, str, str, Optional[str]]]:
        return bound_population()

    def profile(self, label: str, klass: str, path: str,
                family: Optional[str]):
        """The face, as the object :meth:`measure_face` reads.

        The default is ``measure_settling.SettlingProfile``; a probe that
        wants the plainer ``measure_wide.WideProfile``, a ``ProbeProfile``
        subclass or the raw path overrides this.
        """
        from measure_settling import SettlingProfile          # heavy import

        return SettlingProfile(path, label, klass, family)

    def on_face(self, label: str, klass: str, profile,
                row: Dict[str, Any]) -> None:
        """Hook: called for every face that produced a reading (census)."""

    def sweep(self, *, faces: Optional[Sequence] = None, guard: bool = True,
              skip_empty: bool = True,
              banner: Optional[str] = "bound population: {n} wide2 text faces",
              note: Optional[str] = None) -> Sweep:
        """Measure every face of the population.

        *faces* overrides the population (a probe with a second, wider set
        to summarise); *guard* reports and skips a face that raises instead
        of aborting the run; *skip_empty* drops a face whose reading is empty
        (every one of its sites skipped by the probe's own guards).
        ``profile.failures``, where the profile carries them, is collected
        into :attr:`Sweep.failures`.
        """
        faces = self.population() if faces is None else faces
        if banner:
            print(banner.format(n=len(faces)), flush=True)
        measures: Dict[str, Dict[str, Any]] = {}
        classes: Dict[str, str] = {}
        failures: Dict[str, List[str]] = {}
        for label, klass, path, family in faces:
            try:
                face = self.profile(label, klass, path, family)
                row = self.measure_face(face)
                if skip_empty and not row:
                    continue
                self.on_face(label, klass, face, row)
            except Exception as exc:                          # noqa: BLE001
                if not guard:
                    raise
                print(f"  !! {label}: {type(exc).__name__}: {exc}")
                failures[label] = [f"{type(exc).__name__}: {exc}"]
                continue
            measures[label] = row
            classes[label] = klass
            if getattr(face, "failures", None):
                failures[label] = list(face.failures)
        if note:
            print(note.format(n=len(measures)), flush=True)
        return Sweep(measures, classes, failures)

    # -- the analysis -------------------------------------------------------

    def _keep(self, row: Dict[str, Any], keep: Sequence[str],
              mode: str) -> Dict[str, Any]:
        if mode == "all":
            return dict(row)
        out = {}
        for k, v in row.items():
            if k not in keep:
                continue
            if mode in ("number", "finite") and not isinstance(v, (int, float)):
                continue
            if mode == "finite" and not np.isfinite(v):
                continue
            out[k] = v
        return out

    def analyse(self, measures: Dict[str, Dict[str, Any]], *,
                keep: Optional[Sequence[str]] = None,
                mode: Optional[str] = None, **kw
                ) -> Tuple[List[Dict], Dict]:
        """Per-face readings through ``analyze_wide``'s verdict bar.

        The one call every probe makes: wrap each face's readings in the axes
        ``analyze_wide.axes_of`` knows it by, put the lot through
        :func:`analyze_wide.analyse`, and hand back its rows unfiltered.
        """
        keep = self.landed if keep is None else keep
        mode = self.keep if mode is None else mode
        blob = {"fonts": {label: {**analyze_wide.axes_of(label),
                                  "measures": self._keep(row, keep, mode)}
                          for label, row in measures.items()}}
        return analyze_wide.analyse(blob, **{**self.analyse_kw, **kw})

    def stamp(self, rows: Sequence[Dict], *,
              keep: Optional[Sequence[str]] = None,
              order: Optional[str] = None) -> List[Dict]:
        """The landed half of *rows*, stamped with ``batch`` and ``corpus``."""
        keep = self.landed if keep is None else keep
        got = [r for r in rows if r["measure"] in keep]
        for r in got:
            if self.no_face_names:
                r.pop("argmin", None)
                r.pop("argmax", None)
            if self.batch is not None:
                r["batch"] = self.batch
            r["corpus"] = self.corpus
        if (order or self.order) == "landed":
            rank = {m: i for i, m in enumerate(keep)}
            got.sort(key=lambda r: rank[r["measure"]])
        else:
            got.sort(key=lambda r: r["measure"])
        return got

    def analyse_landed(self, measures: Dict[str, Dict[str, Any]], *,
                       keep: Optional[Sequence[str]] = None,
                       mode: Optional[str] = None) -> List[Dict]:
        """Analyse, then add back the rows measured over a SUBSET.

        A measure only some faces draw cannot clear ``min_n_frac`` of the
        whole population, and dropping it would lose a real reading.  The
        second pass drops that half of the bar for the measures
        :attr:`subset` names, and flags each row it recovers with what its
        population actually was.
        """
        keep = self.landed if keep is None else keep
        rows, _pop = self.analyse(measures, keep=keep, mode=mode)
        rows = [r for r in rows if r["measure"] in keep]
        if self.subset:
            have = {r["measure"] for r in rows}
            sub, _sub_pop = self.analyse(measures, keep=keep, mode=mode,
                                         min_n_frac=0.0)
            for row in sub:
                if row["measure"] in self.subset and row["measure"] not in have:
                    row["flags"] = (list(row.get("flags") or [])
                                    + ["SUBSET-POPULATION"])
                    row["population"] = self.subset[row["measure"]]
                    rows.append(row)
        return rows

    def dropped(self, rows: Sequence[Dict],
                keep: Optional[Sequence[str]] = None) -> List[str]:
        """Measures this probe meant to land that did not clear the bar."""
        keep = self.landed if keep is None else keep
        got = {r["measure"] for r in rows}
        return [m for m in keep if m not in got]

    def report_missing(self, rows: Sequence[Dict],
                       keep: Optional[Sequence[str]] = None) -> List[str]:
        """Say which measures this probe meant to land and the bar dropped.

        Named, never silent: a row that falls under ``analyze_wide``'s
        population bar has been measured and withheld, and the reader is owed
        the list.
        """
        missing = self.dropped(rows, keep)
        if missing:
            print(f"  !! {len(missing)} measure(s) did not clear the "
                  f"population bar: " + " ".join(missing))
        return missing

    def ours(self, measure: Callable[[object], Dict[str, Any]],
             builds: Sequence[Tuple[str, str, str]],
             build: Callable[[str, str], object]) -> Dict[str, Dict[str, Any]]:
        """``{name: readings}`` over our own builds, one entry per build.

        A build that fails is REPORTED and skipped, not fatal: the population
        rows are the probe's product and our own columns are the control
        beside them.
        """
        out: Dict[str, Dict[str, Any]] = {}
        for name, renderer, genome in builds:
            try:
                out[name] = measure(build(renderer, genome))
            except Exception as exc:                          # noqa: BLE001
                print(f"  !! ours/{name}: {type(exc).__name__}: {exc}")
        return out

    def report(self, rows: Sequence[Dict], dropped: Sequence[str] = ()) -> None:
        """One line per landed row, one per row the population bar dropped."""
        for r in rows:
            print(f"  {r['verdict']:9s} {r['measure']:38s} n {r['n']:2d}  "
                  f"mean {r['mean']:.4f}  sd {r['sd']:.4f}  "
                  f"range {r['range']:.4f}  [{r['min']:.3f}, {r['max']:.3f}]  "
                  f"tol {r['tol']}")
        for measure in dropped:
            print(f"  DROPPED   {measure}: too sparse for the population bar "
                  f"(n < max({analyze_wide.MIN_N_ABS}, "
                  f"{analyze_wide.MIN_N_FRAC} x population))")

    # -- the blob -----------------------------------------------------------

    def header(self, **extra) -> Dict[str, Any]:
        """The keys every probe's sidecar carries, plus whatever it adds."""
        out: Dict[str, Any] = {"generated_by": f"tools/{self.module}.py",
                               "corpus": self.corpus}
        if self.round_note:
            out["round"] = self.round_note
        if self.batch is not None:
            out["batch"] = self.batch
        if self.method is not None:
            out["method"] = self.method
        if self.expected is not None:
            out["pre_registered"] = self.expected
        if self.population_note:
            out["population_note"] = self.population_note
        out.update(extra)
        return out

    def domains_for(self, rows: Sequence[Dict]) -> Dict[str, Dict[str, Any]]:
        """The typing entry for every row this run landed.

        The evidence runner refuses a run with a row it has no domain entry
        for, so this is where a probe's ``domains`` table is bound to what it
        actually produced.
        """
        return {r["measure"]: self.domains[r["measure"]] for r in rows
                if r["measure"] in self.domains}

    def official_run(self, **kw) -> Dict[str, Any]:
        """The default run: sweep, analyse, stamp, report, return the blob.

        The evidence runner calls exactly this, on every probe, and reads
        ``rows`` and ``domains`` from what comes back.
        """
        sweep = self.sweep()
        rows, _pop = self.analyse(sweep.measures)
        landed = self.stamp(rows)
        dropped = self.dropped(landed)
        self.report(landed, dropped)
        return self.header(fonts=sweep.measures, classes=sweep.classes,
                           rows=landed, dropped_rows=dropped,
                           domains=self.domains_for(landed))

    # -- the reproduction guard --------------------------------------------

    def replication_profiles(self) -> List[Tuple[str, Any]]:
        """``[(role, profile)]`` for the replication set.

        One representative per style class, addressed by ROLE: which face a
        role resolves to is the population's own selection rule's answer,
        recomputed at run time and never spelled in a tool
        (``tools/replication.py``).
        """
        return replication.profiles()

    def readings(self) -> Dict[str, Dict[str, Any]]:
        """``{role: {measure: value}}`` over the replication set."""
        return {role: self.measure_face(p)
                for role, p in self.replication_profiles()}

    def _round(self, value):
        return (round(float(value), self.places)
                if isinstance(value, (int, float)) and not isinstance(value, bool)
                else value)

    def compare(self, expected: Dict[str, Dict[str, Any]],
                live: Dict[str, Dict[str, Any]], *,
                by_role: bool = False) -> List[str]:
        """Every published number that this code no longer reproduces.

        *expected* is ``{measure: {role: value}}``; *live* is
        ``{role: {measure: value}}`` -- or, with ``by_role``, already in
        ``expected``'s own shape.
        """
        bad: List[str] = []
        for measure, cells in sorted(expected.items()):
            for role, want in cells.items():
                got = (live.get(measure, {}).get(role) if by_role
                       else live.get(role, {}).get(measure))
                if self._round(got) != self._round(want):
                    bad.append(f"{measure} {role}: {got!r} != {want!r}")
        return bad

    def verdict(self, bad: Sequence[str], n: int) -> int:
        """Print a guard's answer and return its exit code."""
        if bad:
            print("REPRODUCTION FAILED:")
            for line in bad:
                print("  " + line)
            return 1
        print(f"reproduction: every number this batch published reproduced "
              f"({n} readings)")
        return 0

    def check(self) -> int:
        """Assert this code reproduces ``expected`` over the replication set."""
        if not self.expected:
            print("no pre-registered table: nothing to reproduce")
            return 0
        live = self.readings()
        bad = self.compare(self.expected, live)
        return self.verdict(bad, sum(len(v) for v in self.expected.values()))

    # -- the command line ---------------------------------------------------

    def arguments(self, ap: argparse.ArgumentParser) -> None:
        """Hook: add this probe's own flags."""

    def dispatch(self, args) -> Optional[int]:
        """Hook: handle this probe's own flags; return an exit code or None."""
        return None

    def run_kwargs(self, args) -> Dict[str, Any]:
        """Hook: this probe's own flags, as ``official_run`` keywords."""
        return {}

    def out_path(self) -> Optional[str]:
        return os.path.join(WIDE, self.out) if self.out else None

    def main(self, argv: Optional[Sequence[str]] = None) -> int:
        mod = sys.modules.get(self.module)
        ap = argparse.ArgumentParser(
            description=(mod.__doc__ or "").strip().splitlines()[0]
            if mod and mod.__doc__ else None)
        ap.add_argument("--check", action="store_true",
                        help="reproduce every number this batch published, "
                             "over the replication set")
        ap.add_argument("--out", default=self.out_path(),
                        help="where the gitignored sidecar goes")
        self.arguments(ap)
        args = ap.parse_args(argv)

        done = self.dispatch(args)
        if done is not None:
            return done
        if args.check:
            return self.check()

        blob = self.official_run(**self.run_kwargs(args))
        if args.out:
            os.makedirs(os.path.dirname(args.out), exist_ok=True)
            with open(args.out, "w") as fh:
                json.dump(blob, fh, indent=1, sort_keys=self.sort_keys)
            print(f"\nwrote {args.out}")
        return 0


def expose(instance: "Probe", namespace: Dict[str, Any]) -> None:
    """Bind a probe's methods as module-level names.

    ``official_run`` is what the evidence runner asks a module for and
    ``main`` is what ``python tools/measure_x.py`` runs; ``measure_face``,
    ``check`` and ``replication_profiles`` are what the test suite and the
    other probes call by name.
    Every one of them is the instance's own bound method, so there is one
    implementation and the module-level name is a view of it.
    """
    namespace["PROBE"] = instance
    for name in ("official_run", "main", "check", "measure_face",
                 "replication_profiles"):
        namespace.setdefault(name, getattr(instance, name))


# ---------------------------------------------------------------------------
# the registry
# ---------------------------------------------------------------------------

class Spec(NamedTuple):
    """One entry of :data:`PROBES`."""

    module: str
    #: the ``batch`` stamp(s) its rows carry; ``None`` is an unstamped row
    stamps: Tuple[Optional[str], ...]
    #: what it measures, one sentence, for the order table
    what: str

    def load(self):
        """The module's probe -- its :class:`Probe`, or the module itself.

        A module with no ``PROBE`` is on the escape hatch: it carries a
        module-level ``official_run()`` of its own and the runner calls that.
        """
        mod = importlib.import_module(self.module)
        return getattr(mod, "PROBE", mod)


#: The probes, in the order the evidence runner runs them.
#:
#: One entry per probe that PRODUCES rows.  Deliberately absent are the tools
#: that write their own artifacts and no verdict row -- ``measure_pair_gaps``,
#: ``measure_population_band``, ``measure_population_pairgaps``,
#: ``measure_counters``, ``measure_diagonals``, ``measure_refs``,
#: ``style_space``.
PROBES: Tuple[Spec, ...] = (
    Spec("measure_wide2", (None, "0b"),
         "the base pipeline: every wide property and every batch-0b settling "
         "property over the manifest's population, through analyze_wide's bar"),
    Spec("measure_digit_variants", ("18",),
         "the open 4 and the barred 7"),
    Spec("measure_probe_batch", ("19",),
         "l's tail, 1's flag and their bows"),
    Spec("measure_shape_quality", ("wave5",),
         "the shape-quality readings"),
    Spec("measure_five_corner", ("five-corner",),
         "the corner diagnosis on 5's bowl"),
    Spec("measure_punctuation", ("punctuation",),
         "the punctuation measurements"),
    Spec("measure_symbols", ("symbols",),
         "the straight marks and the single-line symbols"),
    Spec("measure_operators", ("operators",),
         "the maths operators and the two wave marks"),
    Spec("measure_brackets", ("brackets",),
         "the square brackets and the curly braces"),
    Spec("measure_signs", ("signs",),
         "the number sign and the percent sign"),
    Spec("measure_asterisk", ("asterisk",),
         "the asterisk in its five- and six-pointed forms"),
    Spec("measure_dollar", ("dollar",),
         "the dollar sign"),
    Spec("measure_at", ("at",),
         "the at sign"),
    Spec("measure_ampersand", ("ampersand",),
         "the ampersand"),
    Spec("measure_taper", ("20-taper",),
         "the four pre-registered taper probes"),
    Spec("measure_owner_round", ("owner-round",),
         "four observations about the rendered set"),
    Spec("measure_question_tail", ("question-tail",),
         "the question mark's tail"),
    Spec("measure_serif", ("serif",),
         "the serif readings"),
    Spec("measure_samples", ("sample-migration", "sample-migration-2"),
         "the sample migration and its re-probe"),
    Spec("measure_corner_orientation", ("corner-orientation",),
         "terminal cut planes"),
    Spec("measure_terminal_cut", ("terminal-cut",),
         "the humanist cut"),
    Spec("measure_j_tail", ("j-tail",),
         "the lowercase j's tail"),
    Spec("measure_cap_width", ("cap-width",),
         "every capital's ink width over cap height"),
    Spec("measure_ledger_offsets", ("ledger-offsets",),
         "the skeleton behind the ink: the centreline rows the ledger's "
         "controls and turn neutrals need"),
    Spec("measure_seed_queue", ("seed-queue",),
         "the seed queue: the rows the ledger's 38 honest unmeasured values "
         "pre-register"),
    Spec("measure_aperture_terminal", ("aperture-terminal",),
         "the cut plane at the free end of a CURVE: the six terminal roles "
         "no other probe reaches"),
    Spec("measure_font_tables", ("font-tables",),
         "the two dials a face states in its own TABLES rather than in its "
         "ink: the word-space advance and the kern maximum"),
    Spec("measure_exponent", ("exponent",),
         "a bowl's superellipse exponent, read off the skeleton's four "
         "quadrants: the quantity `bowl.squareness` had only a proxy for"),
    Spec("measure_branch", ("branch",),
         "where a bowl BRANCHES from its stem, on the medial axis: the band "
         "`bowl.attach_inset` states, which no transverse-run centreline "
         "can reach"),
    Spec("measure_bowl_density", ("bowl-density",),
         "TEST-PLAN section b's junction density where a bowl branches from "
         "its stem on the population, the node located on the skeleton: "
         "what the branch band's floor would be at those sites"),
    Spec("measure_junction_sites", ("junction-sites",),
         "TEST-PLAN section b's junction density on the population at the "
         "x's and plus's crossing and the angle brackets' and braces' "
         "vertices: the sites our builds are pinned out of band at"),
    Spec("measure_departure", ("departure",),
         "the angle a stroke leaves its host at on the skeleton -- n's and "
         "h's arch from the stem -- the reading $shoulder.entry_angle named"),
    Spec("measure_at_mouth", ("at-mouth",),
         "the at sign's mouth: the white gap between its tail's tip and the "
         "sweep's rising side, the neutral throat of the aperture the "
         "description declares there"),
    Spec("measure_shoulder_notch", ("shoulder-notch",),
         "the shoulder's notch -- how far below the crown an arch's outer "
         "edge leaves its stem -- and the inner springing, on n h m r: the "
         "ink correlates of the arch's obliquity and springing"),
    Spec("measure_arch_weight", ("arch-weight",),
         "the arch's thickness perpendicular to its centreline at the "
         "springing run, the crown and the descent: the weight ramp the "
         "population draws along an arch"),
    Spec("measure_arch_crown", ("arch-crown",),
         "the column at which an arch's centreline crowns, as a fraction of "
         "the gap between its stems, on n h u: where the constructor puts "
         "the crown"),
    Spec("measure_terminal_swell", ("terminal-swell",),
         "how wide a curved stroke is at its free end -- a ball, a cut or a "
         "thinning -- at fourteen terminal sites, in lowercase stems"),
    Spec("measure_spacing_multipliers", ("spacing-multipliers",),
         "the spacing engine's side-class multipliers per face, read with the "
         "engine's own body-line reading: how much white a class's designers "
         "give flat, round, diagonal and open sides"),
    Spec("measure_junction_angle", ("junction-angle",),
         "WHERE ROUND a ring host a branch leaves it: the six meetings "
         "whose ten `near:` hints the corpus stated as projection inputs"),
    Spec("measure_slab_sites", ("slab-sites",),
         "which structural sites a serif face finishes with a slab: the ink "
         "an end grows over its stroke at stem feet, a diagonal's foot under "
         "an apex or under a bar, a lone diagonal's ends, an arm's free end "
         "off a framed or a spanning stem, and a bowl's jaw"),
    Spec("measure_hook_reach", ("hook-reach",),
         "where the double-storey a's hook ends -- its leftmost ink from the "
         "glyph's ink left -- and the direction of the face that cuts it"),
    Spec("measure_terminal_end", ("terminal-end",),
         "where the six's head, the nine's and five's tails and the "
         "three's two arcs end: the middle of the face that cuts each, in "
         "the frame the corpus places the end in"),
    Spec("measure_spine_tangent", ("spine-tangent",),
         "the direction of the S's and s's spine centreline where it crosses "
         "its middle: the quantity the inflection's tangent names"),
    Spec("measure_spine_fullness", ("spine-fullness",),
         "how full the S's and s's bowls are: the superellipse exponent of "
         "the spine centreline's crown and base quadrants, the quantity "
         "spine.tension names through kappa(n)"),
    Spec("measure_spine_lean", ("spine-lean",),
         "how far the S's and s's upper half stands over its lower: the "
         "offset between the two halves' ink extents, the letter's lean"),
    Spec("measure_two_shoulder", ("two-shoulder",),
         "how the 2's head turns into its diagonal: the sharpest turn of the "
         "centreline between the head's right side and the diagonal, and "
         "where that turn is done"),
    Spec("measure_waist_thickness", ("waist-thickness",),
         "how thick the B's waist is: the ink between its counters over its "
         "own top and bottom bars at the same cuts, one shared bar reading 1"),
    Spec("measure_hook_shape", ("hook-shape",),
         "the column the nine's tail turns at, and how far the six's head "
         "and the nine's tail turn over their last stretch"),
    Spec("measure_side_upright", ("side-upright",),
         "how far the six's left side and the nine's right side stand "
         "upright from their widest point before they turn"),
    Spec("measure_digit_width", ("digit-width",),
         "every digit's ink width over cap height"),
    Spec("measure_lc_width", ("lc-width",),
         "the f's, r's, a's, v's, x's, m's, w's and k's ink width over "
         "x-height"),
    Spec("measure_g_link", ("g-link",),
         "where the double-storey g's loop starts and how long its link "
         "runs, how tall its loop and loop counter stand, and how evenly "
         "its link carries its weight"),
    Spec("measure_join_nick", ("join-nick",),
         "the deepest nick -- a step, or a dent cornered on both sides -- "
         "an eighth of a stem long or shorter in the outlines of the "
         "letters whose strokes join"),
    Spec("measure_stem_past_bowl", ("stem-past-bowl",),
         "how far a stem's free end stands past where its bowl's outer edge "
         "leaves it, at a b d's foot and p q's top"),
    Spec("measure_bowl_entry", ("bowl-entry",),
         "how a bowl enters its stem at the stem's free end: where its "
         "centreline crosses the edge, at what angle, how thin it is there "
         "and over how long a stretch it recovers"),
    Spec("measure_g_tail", ("g-tail",),
         "where the single-storey g's tail turns off its stem: the top of "
         "the superellipse quadrant fitted to its outer edge"),
    Spec("measure_two_stroke_junctions", ("two-stroke-junctions",),
         "TEST-PLAN section b's junction density where only two strokes "
         "meet -- joints, tangents, vertices, apexes -- the sites located "
         "on the ridge, the reference read under four candidate rules"),
    Spec("measure_tail_weight", ("tail-weight",),
         "how heavy a tail is through its turn: where its outer edge runs "
         "at 45 degrees and where it runs horizontal, over the stem and "
         "over the round's own reading"),
    Spec("measure_junction_ink", ("junction-ink",),
         "each stroke's width square to its course as it approaches a "
         "junction, over its own plain run: the stroke ending at a tee or "
         "branch, the stroke passing through it, and both strokes of a "
         "crossing"),
    Spec("measure_diagonal_reach", ("diagonal-reach",),
         "how far a serif reaches past each flank of a diagonal stroke's "
         "end, inner and outer, lowercase and capital"),
    Spec("measure_open_tail", ("open-tail",),
         "where the e's and the c's lower terminal ends -- its rightmost "
         "ink below the throat and that ink's height -- the direction it "
         "arrives in, and the face that cuts the e's"),
    Spec("measure_cap_bowl", ("cap-bowl",),
         "how far each contour of a capital's bowl (B's two, D's, P's, R's) "
         "runs level from the stem's flank, and the superellipse exponent of "
         "its quarter"),
    Spec("measure_comma_tail", ("comma-tail",),
         "where the comma's head stands across the mark, and the direction, "
         "cut and thinning of its tail's end"),
    Spec("measure_bowl_modulation", ("bowl-modulation",),
         "how a round stroke's thickness moves around its turn: the stress "
         "angle around the o and the bowls, the a's short lower quadrant "
         "over the o's, and the least radius the a's bowl counter turns at"),
    Spec("measure_crotch_radius", ("crotch-radius",),
         "how round a concave inside corner is drawn: where a straight "
         "stroke ends square on a straight stroke (H E F T t f) and at the "
         "branch crotches (the n h m r springing notch, the R's leg, the "
         "K's and k's V), as the radius of the circular fillet that cuts "
         "the corner as far"),
    Spec("measure_arm_reach", ("arm-reach",),
         "how far the k's and K's arm reaches against the leg: the arm's "
         "rightmost ink near the x-height (cap height) over the leg's near "
         "the baseline"),
)


def table() -> str:
    """The registry, as the markdown table ``tools/README.md`` reproduces."""
    lines = ["| # | tool | batch stamp | what it measures |",
             "|---|---|---|---|"]
    for i, spec in enumerate(PROBES, 1):
        tags = ", ".join("(unstamped)" if s is None else f"`{s}`"
                         for s in spec.stamps)
        lines.append(f"| {i} | `tools/{spec.module}.py` | {tags} | "
                     f"{spec.what} |")
    return "\n".join(lines)


if __name__ == "__main__":                                  # pragma: no cover
    print(table())
