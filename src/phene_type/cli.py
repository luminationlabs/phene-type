"""``phene-type`` command line: validate, build, eval-skeletons.

The CLI *is* the pipeline driver's front end (ARCHITECTURE §2): it loads the
corpus and a genome, injects ``renderer_params`` for the chosen renderer,
resolves, renders, cleans and compiles, and surfaces every resolver warning on
stderr rather than swallowing it — a warning that nobody sees is a warning that
does not exist.

It is also the public API's **sufficiency proof**.  ``validate``, ``build``,
``eval`` and ``eval-skeletons`` are written against :mod:`phene_type.api` and
nothing else, so anything this program can do, a third party can do.  The
four curation commands — ``lint``, ``evidence``, ``ledger`` and
``fonts check`` — reach into ``phene_type.schema`` and ``phene_type.fonts`` on
purpose: they audit the corpus, the ledger and the reference measurements,
and the faces those are measured from, for whoever maintains them.
``docs/API.md`` §2 records why they are not public.

Commands
--------
``phene-type validate [--genome G]``
    Run the schema and DESCRIPTION-SPEC §10 rule set over the shipped corpus
    (and the genome's parameter names, alternates and alternate conflicts when one is
    named).  Exit 1 on any error.
``phene-type build --genome G --renderer R``
    Build ``build/phene-type-<genome>-<renderer>.otf`` (or ``--out PATH``)
    and, unless ``--no-specimens``, the TEST-PLAN §g sheets under
    ``build/eval/<genome>/``.  The default name carries both the style and
    the renderer, so no two builds overwrite each other.  With no
    ``--renderer`` the genome is drawn by the renderer its own file names
    (``genome.renderer``): ``grotesque`` for the sans genomes, ``serif`` for
    the slab serif.
``phene-type build --preview NAME``
    Build a PREVIEW genome (``api.preview_genomes()``) with the renderer it
    names, into ``build/phene-type-<genome>-preview.otf``, its family name
    ending ``Preview``.  A preview is installed but not shipped.  There is
    none at present, so the option refuses every name.
``phene-type eval --genome G --renderer R``
    Build (with no ``--renderer``, by the genome's own renderer, as
    ``build`` does), then score TEST-PLAN §a (shape vs the references), §b (junction
    density), §c (spacing, kern-off tier) and §d (rhythm and texture),
    plus the structural sanity checks, and the two population tiers of
    EVALUATION-POPULATION §2 — tier 1, the resolved skeleton against the wide
    corpus (``skeleton.json`` / ``skeleton.md``), and tier 2, this pair's ink
    against the population's envelope (``envelope.json`` / ``envelope.md``);
    §c carries the population's pair-gap band beside its fit-set deviation.
    Writes ``scores.json`` / ``scores.md``,
    ``spacing.json`` / ``spacing.md``, ``rhythm.json`` / ``rhythm.md`` and — when
    the genome kerns — ``kerning.json`` / ``kerning.md`` (§c's kerned tier) plus
    ``kern-plan.json`` / ``kern-plan.md`` (the plan and the generated ``.fea``)
    next to the specimen sheets under ``build/eval/<genome>/``.  Exit 1 when a
    gate fails.  A showcase renderer (``docs/RENDERERS.md`` §8) is not
    scored: eval exits 1 before building, saying why.
``phene-type eval-skeletons [--genome G]``
    Write the resolver's skeleton SVGs and canonical JSON dump — the debugging
    view that TEST-PLAN §f2's measurements are taken from.
``phene-type lint [--gate] [--rule v2|spec-10.7]``
    DESCRIPTION-SPEC §10.7's coarse-vocabulary linter (F4) plus the
    F6 essence census.  **Gating**: ``validate`` runs it as part of the rule
    set, so a fresh off-grid literal with no evidence tag fails the build.  The
    default rule is ``v2`` -- evidence tags only; ``--rule spec-10.7`` is
    §10.7's older reading, which admits a comment exception (V2 §2.0 item 18).
``phene-type evidence [--verdicts P] [--domains P]``
    The F5 evidence audit: every citation re-resolved against the wide corpus
    for existence, verdict, value tolerance, domain and subject binding, plus
    the report-only reverse direction (INVARIANT rows nothing claims).
``phene-type fonts check [--all]``
    Read ``refdata/fonts.yaml`` and say, for every
    face a derivation needs, whether the file is present, missing or a
    different file than the one the shipped numbers came from — and what each
    absence would affect.  Exit 1 when the population's own claim is at stake.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from phene_type import api
from phene_type.api import Diagnostic, PheneTypeError
# `corpus_root` is internal and is used for ONE thing: the `--corpus` help
# string's default.  Every workflow below goes through `phene_type.api`.
from phene_type.schema.loader import corpus_root

__all__ = ["main"]

DEFAULT_GENOME = "neutral-grotesque"
DEFAULT_BUILD_DIR = Path("build")
#: The static rule sets ``build`` offers (``phene_type.api.build``'s
#: ``validate=``).  Spelled here rather than imported, because the CLI is the
#: public API's sufficiency proof and reaches the pipeline through
#: ``phene_type.api`` alone.
VALIDATION_LEVELS = ("full", "structural", "none")


def default_font_path(genome: str, renderer: str) -> Path:
    """Where ``build`` writes a font when no ``--out`` is given: named after
    the style and the renderer, so two styles, or one style under two
    renderers, never write the same file."""
    return DEFAULT_BUILD_DIR / f"phene-type-{genome}-{renderer}.otf"


def _report(diagnostics: Sequence[Diagnostic], stream) -> int:
    if diagnostics:
        print(api.format_diagnostics(diagnostics), file=stream)
    return sum(1 for d in diagnostics if d.severity == "error")


def _validate(args: argparse.Namespace) -> int:
    corpus = api.load_corpus(args.corpus)
    genome = api.load_genome(args.genome) if args.genome else None
    diagnostics = api.validate(corpus, genome)
    errors = _report(diagnostics, sys.stderr)
    if errors:
        print(f"validate: {errors} error(s)", file=sys.stderr)
        return 1
    warnings = len(diagnostics)
    print(f"validate: {len(corpus.characters)} character(s) OK"
          + (f", {warnings} warning(s)" if warnings else ""))
    return 0


def _build(args: argparse.Namespace) -> int:
    corpus = api.load_corpus(args.corpus)
    preview = getattr(args, "preview", None)
    if preview is not None:
        # The preview door (docs/API.md, "Previews"): by name, with the
        # renderer the genome itself names unless one is given, and labelled
        # in the font's own name and on the console.
        genome = api.load_genome(preview, preview=True)
        args.renderer = args.renderer or genome.renderer
        family = f"PheneType {genome.name} Preview"
        default_out = DEFAULT_BUILD_DIR / f"phene-type-{genome.name}-preview.otf"
        print(f"build: {genome.name} is a PREVIEW, not a shipped genome -- it "
              "has not met the bar its own round set, and its outlines may "
              "change", file=sys.stderr)
    else:
        genome = api.load_genome(args.genome)
        args.renderer = args.renderer or genome.renderer
        family = None
        default_out = default_font_path(genome.name, args.renderer)
    result = api.build(corpus, genome, renderer=args.renderer, seed=args.seed,
                       family=family,
                       validate=getattr(args, "validate", "full"))
    _report(result.warnings, sys.stderr)

    out = Path(args.out) if args.out else default_out
    api.save_font(result.font, out)
    print(f"build: {out} ({len(result.compiled)} glyphs, renderer "
          f"{args.renderer}, genome {genome.name}"
          + (", PREVIEW" if preview is not None else "") + ")")

    if args.specimens:
        # Pillow is in the `eval` extra, not the core install: a core install
        # builds fonts, and only the specimen sheets need a rasteriser.
        try:
            from phene_type.evaluate import specimen
        except ImportError as exc:
            print(f"build: no specimens ({exc}); the sheets need Pillow -- "
                  "`pip install phene-type[eval]`, or pass --no-specimens",
                  file=sys.stderr)
            return 0

        directory = Path(args.eval_dir) if args.eval_dir else (
            DEFAULT_BUILD_DIR / "eval" / genome.name)
        written = specimen.write_all(result, directory=directory,
                                     genome=genome, renderer=args.renderer)
        for path in written:
            print(f"specimen: {path}")
    return 0


def _eval(args: argparse.Namespace) -> int:
    import json

    from phene_type.build import features
    # §c (spacing), §d (rhythm), tier 2 (the ink envelope) and the specimen
    # sheets are deliberately NOT part of the public API (docs/API.md §2):
    # they score a compiled font against reference material that is not
    # distributable -- the metric bands, or the wide faces themselves.  §a/§b
    # go through `api.evaluate`.
    from phene_type.evaluate import (envelope, gates, rhythm, skeleton_eval,
                                     spacing_eval, specimen)

    genome = api.load_genome(args.genome)
    args.renderer = args.renderer or genome.renderer
    # A showcase renderer is not scored against the population: refuse
    # before building rather than print numbers that mean nothing.
    if api.renderers.describe(args.renderer).tier == "showcase":
        raise api._showcase_refusal(args.renderer)
    corpus = api.load_corpus(args.corpus)
    result = api.build(corpus, genome, renderer=args.renderer, seed=args.seed)
    _report(result.warnings, sys.stderr)

    directory = Path(args.out) if args.out else (
        DEFAULT_BUILD_DIR / "eval" / genome.name)
    references = specimen.load_references(args.refdata)
    if not references:
        print("eval: no reference fonts found under "
              f"{args.refdata}; the shape comparison against them (§a's "
              "IoU and HD95) is skipped, and §a's structural checks "
              "still run", file=sys.stderr)
    report = api.evaluate(result, refdata=args.refdata, references=references)
    for path in gates.write(report, directory):
        print(f"scores: {path}")

    # Tier 1 (EVALUATION-POPULATION §2.2): the resolved SKELETON against the
    # wide corpus's population rows, before any renderer touches it.  It is
    # the resolver's score over this corpus and genome, which is why it is
    # reported apart from §a and never folded into it.
    bones = api.evaluate_skeleton(
        api.resolve(corpus, genome, seed=args.seed), genome=genome)
    _write_report(directory, "skeleton", bones.to_json(),
                  skeleton_eval.markdown(bones))
    share = "n/a" if bones.headline is None else f"{bones.headline:.1%}"
    print(f"eval: tier 1 ({genome.name}, renderer-free) skeleton inside the "
          f"population on {len(bones.inside)}/{len(bones.read)} measures "
          f"({share}); outliers {len(bones.outliers)}")

    # §c and §d run on the compiled OTF (TEST-PLAN §0), not on the outlines
    shaped_references = spacing_eval.load_reference_fonts(args.refdata)
    # §c's second reading (EVALUATION-POPULATION §2.3): each pair against the
    # wide population's own range, beside the fit-set deviation.  Empty when
    # the band has not been measured; the report then carries no such column.
    pair_population = spacing_eval.load_population_pairgaps(
        Path(args.refdata) / "wide" / spacing_eval.POPULATION_PAIRGAPS_PATH.name)
    spacing = spacing_eval.evaluate(
        result.font, genome=genome.name, renderer=args.renderer,
        references=shaped_references,
        stem=float(genome.weights["stem"]), population=pair_population)
    _write_report(directory, "spacing", spacing.to_json(),
                  spacing_eval.markdown(spacing))
    # §c's second column: the same corpus plus the kern-pair probe list,
    # shaped with the generated GPOS on.  Only meaningful once the build kerns.
    kerned = None
    if result.kerning is not None:
        kerned = spacing_eval.evaluate(
            result.font, genome=genome.name, renderer=args.renderer,
            references=shaped_references,
            stem=float(genome.weights["stem"]), kern=True,
            kern_cap_units=result.kerning.cap_units,
            population=pair_population)
        _write_report(directory, "kerning", kerned.to_json(),
                      spacing_eval.markdown(kerned))
        _write_report(directory, "kern-plan",
                      json.dumps(result.kerning.as_dict(), indent=2,
                                 sort_keys=True) + "\n",
                      features.feature_text(result.kerning))
    texture = rhythm.evaluate(result.font, genome=genome.name,
                              renderer=args.renderer,
                              references=shaped_references)
    _write_report(directory, "rhythm", texture.to_json(),
                  rhythm.markdown(texture))
    # Tier 2 (EVALUATION-POPULATION §2.3): this renderer/genome pair's ink
    # against the wide corpus's consensus, never "the engine's" score.  The
    # population is whatever wide faces are on disk; a clean clone has none,
    # and the report says so rather than scoring against nobody.
    wide_dir = Path(args.refdata) / "wide"
    population = envelope.load_population(wide_dir)
    band_path = wide_dir / envelope.POPULATION_BAND_PATH.name
    # §4.5's second reading: the same three numbers over the genome's own
    # declared class, reported BESIDE the population's and gating nothing.
    # The population columns are untouched -- rule 6 makes them the bar.
    class_band_path = wide_dir / envelope.POPULATION_BAND_CLASS_PATH.name
    ink = envelope.evaluate(result, population,
                            band=band_path if band_path.is_file() else None,
                            style_class=genome.style_class,
                            class_band=(class_band_path
                                        if class_band_path.is_file() else None),
                            classes=envelope.face_classes(wide_dir))
    _write_report(directory, "envelope", ink.to_json(), envelope.markdown(ink))
    if ink.summary:
        below = ink.summary.get("glyphs_below_band")
        banded = ink.summary.get("glyphs_banded")
        print(f"eval: tier 2 ({genome.name}/{args.renderer}) median soft IoU "
              f"vs population {ink.summary['median_soft_iou']}, inside "
              f"envelope {ink.summary['median_inside_envelope']:.1%}"
              + (f", below band {below}/{banded}" if banded else ""))
        if "class" in ink.summary:
            print(f"eval: tier 2 class reading ({ink.summary['class']}, n "
                  f"{ink.summary['class_n_faces']}"
                  + (", THIN" if ink.summary.get("class_thin_band") else "")
                  + ") median soft IoU "
                  f"{ink.summary['class_median_soft_iou']}, inside envelope "
                  f"{ink.summary['class_median_inside_envelope']:.1%}, "
                  f"below both {ink.summary.get('glyphs_below_both', 0)}, "
                  f"class-explained "
                  f"{ink.summary.get('glyphs_class_explained', 0)} "
                  f"— REPORT-ONLY (EVALUATION-POPULATION §4.5)")
    else:
        print("eval: tier 2 skipped -- no wide faces under "
              f"{wide_dir}", file=sys.stderr)
    if args.specimens:
        for path in specimen.write_all(result, directory=directory,
                                       genome=genome, renderer=args.renderer,
                                       references=references):
            print(f"specimen: {path}")
    if report.shape:
        print(f"eval: median IoU {report.shape['median_iou']}, min "
              f"{report.shape['min_iou']}, max HD95 {report.shape['max_hd95']}")
    print(f"eval: junction ratios mean {report.junctions.get('mean_ratio')}, "
          f"max {report.junctions.get('max_ratio')}")
    if spacing.deviation:
        print(f"eval: pair-gap deviation mean "
              f"{spacing.deviation['mean']} (gate {spacing_eval.GATES['mean']}), "
              f"max {spacing.deviation['max']} "
              f"(gate {spacing_eval.GATES['max']})")
    if kerned is not None and kerned.deviation:
        print(f"eval: kerned pair-gap deviation mean "
              f"{kerned.deviation['mean']} "
              f"(gate {spacing_eval.KERNED_GATES['mean']}), max "
              f"{kerned.deviation['max']} "
              f"(gate {spacing_eval.KERNED_GATES['max']})")
    if texture.pitch:
        print(f"eval: n-n stem pitch "
              f"{texture.pitch['stem_pitch_per_mille']} pm")
    failures = (list(report.failures)
                + [f"§c {f}" if not f.startswith("§") else f
                   for f in spacing.failures]
                + [f"§d {f}" if not f.startswith("§") else f
                   for f in texture.failures]
                + [f"[kerned] {f}" for f in (kerned.failures if kerned else ())])
    for failure in failures:
        print(f"eval: FAIL {failure}", file=sys.stderr)
    return 0 if not failures else 1


def _write_report(directory: Path, stem: str, body_json: str,
                  body_markdown: str) -> None:
    """Write ``<stem>.json`` and ``<stem>.md`` and announce both."""
    directory.mkdir(parents=True, exist_ok=True)
    for suffix, body in ((".json", body_json), (".md", body_markdown)):
        path = directory / f"{stem}{suffix}"
        path.write_text(body, encoding="utf-8")
        print(f"{stem}: {path}")


def _eval_skeletons(args: argparse.Namespace) -> int:
    from phene_type.resolver.dump import canonical_json, write_skeletons

    corpus = api.load_corpus(args.corpus)
    genome = api.load_genome(args.genome)
    result = api.resolve(corpus, genome)
    _report([d for d in result.diagnostics if d.severity == "warning"],
            sys.stderr)
    directory = Path(args.out) if args.out else (
        DEFAULT_BUILD_DIR / "skeletons" / genome.name)
    directory.mkdir(parents=True, exist_ok=True)
    for path in write_skeletons(result.glyphs, directory):
        print(f"skeleton: {path}")
    dump = directory / f"{genome.name}.json"
    dump.write_text(canonical_json(result.glyphs), encoding="utf-8")
    print(f"dump: {dump}")
    return 0


def _lint(args: argparse.Namespace) -> int:
    from phene_type.schema.lint import lint

    corpus = api.load_corpus(args.corpus)
    # F6's beyond-observed column is per genome (§13.1).  Every shipped genome
    # is reported by default: the number is a fact about a house's excursions,
    # never a gate, so hiding it behind a flag would defeat its purpose.
    genomes = [api.load_genome(name) for name in api.shipped_genomes()]
    report = lint(corpus, gate=args.gate, rule=args.rule, genomes=genomes)
    errors = _report(report.findings, sys.stderr)
    print(f"lint [{args.rule}]: {report.summary()}")
    for name, count in sorted(report.by_file.items(),
                              key=lambda item: (-item[1], item[0])):
        marks = report.marks_by_file.get(name, 0)
        print(f"  {name:<8} {count:>3} non-frame  {marks:>3} unexplained")
    if errors:
        print(f"lint: {errors} error(s)", file=sys.stderr)
        return 1
    if not args.gate and report.findings:
        print(f"lint: {len(report.findings)} finding(s), report-only "
              f"without --gate")
    return 0


def _evidence(args: argparse.Namespace) -> int:
    from phene_type.schema.evidence_check import (
        check_evidence,
        load_wide,
        unclaimed_invariants,
    )

    corpus = api.load_corpus(args.corpus)
    wide = load_wide(args.verdicts, args.domains)
    diagnostics = check_evidence(corpus, wide)
    errors = _report(diagnostics, sys.stderr)
    unclaimed = unclaimed_invariants(corpus, wide)
    print(f"evidence: {len(wide.rows)} wide-corpus row(s), "
          f"{len(diagnostics)} finding(s)")
    if unclaimed:
        print(f"evidence: {len(unclaimed)} INVARIANT row(s) claimed by no "
              f"corpus assertion (report-only):")
        for measure in unclaimed:
            print(f"  {measure}")
    if errors:
        print(f"evidence: {errors} error(s)", file=sys.stderr)
        return 1
    return 0


def _ledger(args: argparse.Namespace) -> int:
    """F10 + F11: the no-magnitudes gate and ledger integrity (v2.1 §9)."""
    from phene_type.schema import loader
    from phene_type.schema.ledger_check import check_ledger, ledger_census
    from phene_type.schema.magnitudes import (check_magnitudes, magnitudes,
                                              registry_magnitudes)

    corpus = api.load_corpus(args.corpus)
    registry_path = (Path(args.corpus) if args.corpus else loader.corpus_root()) \
        / "params.yaml"
    findings = check_magnitudes(corpus, gate=args.gate, registry=registry_path)
    integrity = check_ledger(corpus, gate_baseline=args.gate)
    errors = _report(findings + integrity, sys.stderr)
    census = ledger_census(corpus.observations, corpus)
    print(f"F10: {len(magnitudes(corpus))} authored description magnitude(s), "
          f"{len(registry_magnitudes(registry_path))} registry magnitude(s) "
          f"({'gate' if args.gate else 'report'} mode)")
    print("F11: " + ", ".join(f"{kind} {census[kind]}" for kind in
                              ("universal", "norm", "control", "neutral",
                               "seed"))
          + f"; {census['rows']} row(s), {census['unmeasured']} unmeasured, "
          + f"{census['parked']} parked on "
          + f"{census['disabled_alternates']} disabled alternate(s)")
    # The computed column: how much of the ledger is COMPUTED,
    # and what the rest is still waiting on.  Rule 7 is satisfied when
    # `pending` and `genome-owed` are both zero.
    ledger = corpus.observations
    print(f"F11: computed -- {census['row_read']} row-read neutral(s) of "
          f"{census['row_read'] + census['valued_neutrals']}, "
          f"{census['derived']} derived control(s) of "
          f"{census['derived'] + census['house']}; "
          f"{len(ledger.pending_rows())} row(s) pending a named probe, "
          f"{len(ledger.genome_owed_controls())
             + sum(1 for row in ledger.rows.values()
                   if row.kind == 'neutral' and row.reason and not row.pending)}"
          f" genome-owed, {census['discrepant']} discrepancy/ies")
    if errors:
        print(f"ledger: {errors} error(s)", file=sys.stderr)
        return 1
    return 0


def _fonts_check(args: argparse.Namespace) -> int:
    """Is the drop-in contract actually satisfied?

    Prints a line per manifest entry that is not exactly the file the numbers
    were derived from, says what each absence would affect, and exits 1 when
    the population's own claim is at stake — see
    :attr:`phene_type.fonts.FaceStatus.blocking` for which states those are.
    A complete tree prints counts and nothing else.
    """
    # docs/API.md §2: `phene_type.fonts` is deliberately internal, and this is
    # the curation subcommand that reads it.
    from phene_type import fonts as fonts_manifest

    try:
        manifest = fonts_manifest.load_manifest(args.manifest)
    except FileNotFoundError as absent:
        print(f"fonts check: no manifest at {absent}", file=sys.stderr)
        return 1

    statuses = fonts_manifest.check(manifest)
    by_state: dict[str, list] = {name: [] for name in fonts_manifest.STATES}
    for status in statuses:
        by_state[status.state].append(status)

    print(f"fonts check: {manifest.path}")
    print(f"  {len(manifest)} face(s): {len(manifest.population())} "
          f"population, {len(manifest.consensus())} consensus map, "
          f"{len(manifest.drop_ins())} drop-in, "
          f"{len(manifest.weight_instances())} weight instance")
    print(f"  present {len(by_state['present'])}, "
          f"rebuilt {len(by_state['rebuilt'])}, "
          f"missing {len(by_state['missing'])}, "
          f"checksum-mismatch {len(by_state['mismatch'])}")
    if by_state["rebuilt"]:
        print("  (rebuilt = re-fetched variable-font instance: head's "
              "write-time fields differ, everything it draws is identical)")

    mark = {"present": "ok  ", "rebuilt": "reb ", "missing": "MISS",
            "mismatch": "BAD "}
    for status in statuses:
        entry = status.entry
        if status.state == "present" and not args.all:
            continue
        print(f"  {mark[status.state]} {entry.key:24s} {entry.path}")
        if status.state == "present":
            continue
        print(f"         {entry.family} {entry.style} "
              f"{entry.version} ({entry.licence})")
        if status.state == "mismatch":
            print(f"         want sha256 {entry.sha256} ({entry.size} bytes)")
            print(f"         got  sha256 {status.found_sha256} "
                  f"({status.found_size} bytes)")
            print(f"         want content {entry.content_sha256}")
            print(f"         got  content {status.found_content_sha256}")
        if status.ok:
            continue
        for line in entry.why_it_matters():
            print(f"         affects: {line}")
        if entry.fetch is not None and status.state == "missing":
            print("         get it: python tools/fetch_fonts.py "
                  f"--only {entry.key}")
        elif entry.obtain:
            print(f"         get it: {entry.obtain.get('ships_with', '?')} — "
                  f"copy {entry.obtain.get('system_path', '?')}")

    # a face is named here by its key or by its neutral manifest id, so a
    # CI workflow can excuse the proprietary drop-ins without spelling them
    by_id = {entry.id: entry.key for entry in manifest.entries}
    expected = ({by_id.get(name, name) for name in args.expect_absent.split(",")}
                if args.expect_absent else set())
    unknown = expected - set(manifest.keys)
    if unknown:
        print(f"fonts check: --expect-absent names no such face(s): "
              + ", ".join(sorted(unknown)), file=sys.stderr)
        return 1
    excused = [s for s in statuses
               if s.blocking and s.state == "missing"
               and s.entry.key in expected]
    if excused:
        print(f"fonts check: {len(excused)} face(s) absent by arrangement, "
              f"reported and not fatal: "
              + ", ".join(sorted(s.entry.key for s in excused)))
        print("  what does NOT reproduce on this tree because of that:")
        for status in excused:
            for line in status.entry.why_it_matters():
                print(f"    without {status.entry.key}: {line}")

    blocking = [s for s in statuses if s.blocking and s not in excused]
    if blocking:
        print(f"fonts check: {len(blocking)} face(s) the derivations cannot "
              f"run without: "
              + ", ".join(sorted(s.entry.key for s in blocking)),
              file=sys.stderr)
        return 1
    absent = [s for s in statuses if not s.ok and s not in excused]
    if absent:
        print(f"fonts check: {len(absent)} face(s) outside the population "
              "absent; the population's rows still reproduce, the consensus "
              "map and the fit-set scores do not")
    elif not excused:
        print("fonts check: every face the derivations need is in place")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="phene-type", description="algorithmic type engine")
    parser.add_argument("--corpus", type=Path, default=None,
                        help=f"corpus root (default: {corpus_root()})")
    sub = parser.add_subparsers(dest="command", required=True)

    validate_cmd = sub.add_parser(
        "validate", help="check the corpus (and optionally a genome)")
    validate_cmd.add_argument("--genome", default=None)
    validate_cmd.set_defaults(handler=_validate)

    build_cmd = sub.add_parser("build", help="compile an OTF")
    which = build_cmd.add_mutually_exclusive_group()
    which.add_argument("--genome", default=DEFAULT_GENOME,
                       help="a shipped genome's name, or a path to a genome "
                            f"file (default {DEFAULT_GENOME})")
    which.add_argument("--preview", default=None, metavar="NAME",
                       choices=api.preview_genomes(),
                       help="build a PREVIEW genome instead -- installed, not "
                            "shipped: "
                            + (", ".join(api.preview_genomes())
                               or "none at present"))
    build_cmd.add_argument("--renderer", default=None,
                           help="default: the renderer the genome's own "
                                "file names")
    build_cmd.add_argument("--out", default=None, help="output .otf path")
    build_cmd.add_argument("--eval-dir", default=None,
                           help="where specimens go (default build/eval/<genome>)")
    build_cmd.add_argument("--seed", type=int, default=None,
                           help="the build seed (default: the genome's own). No stage "
                                "reads it yet, so it changes no outline; "
                                "handdrawn's hand is its own option")
    build_cmd.add_argument(
        "--validate", choices=VALIDATION_LEVELS, default="full",
        help="static rule set: full (default, every rule including this "
             "project's authorship discipline), structural (well-formedness "
             "only, for an outside corpus) or none")
    build_cmd.add_argument("--no-specimens", dest="specimens",
                           action="store_false", default=True)
    build_cmd.set_defaults(handler=_build)

    eval_cmd = sub.add_parser(
        "eval", help="score a build against its pass/fail thresholds: "
                     "shape against the reference fonts, junction "
                     "density, spacing, texture and the two population "
                     "scores (TEST-PLAN §a-§d)")
    eval_cmd.add_argument("--genome", default=DEFAULT_GENOME)
    eval_cmd.add_argument("--renderer", default=None,
                          help="default: the renderer the genome's own file "
                               "names")
    eval_cmd.add_argument("--out", default=None,
                          help="where scores and specimens go "
                               "(default build/eval/<genome>)")
    eval_cmd.add_argument("--refdata", type=Path, default=Path("refdata"),
                          help="directory holding the reference fonts")
    eval_cmd.add_argument("--seed", type=int, default=None,
                          help="the build seed (default: the genome's own). No stage "
                               "reads it yet, so it changes no outline; "
                               "handdrawn's hand is its own option")
    eval_cmd.add_argument("--no-specimens", dest="specimens",
                          action="store_false", default=True)
    eval_cmd.set_defaults(handler=_eval)

    skeleton_cmd = sub.add_parser(
        "eval-skeletons", help="write resolver skeleton SVGs and a JSON dump")
    skeleton_cmd.add_argument("--genome", default=DEFAULT_GENOME)
    skeleton_cmd.add_argument("--out", default=None)
    skeleton_cmd.set_defaults(handler=_eval_skeletons)

    lint_cmd = sub.add_parser(
        "lint", help="find numbers written into descriptions that no "
                     "measurement accounts for (report-only; "
                     "DESCRIPTION-SPEC §10.7)")
    lint_cmd.add_argument("--gate", action="store_true",
                          help="treat findings as errors")
    lint_cmd.add_argument("--rule", default="v2",
                          choices=("v2", "spec-10.7"),
                          help="v2: a number off the grid needs an evidence "
                               "tag (the default, and what --gate checks); "
                               "spec-10.7: the retired reading that also "
                               "accepted an explanatory comment, kept for "
                               "calibration only")
    lint_cmd.set_defaults(handler=_lint)

    evidence_cmd = sub.add_parser(
        "evidence", help="re-check every measurement a description cites "
                         "against the population's recorded results "
                         "(F5)")
    evidence_cmd.add_argument("--verdicts", type=Path, default=None)
    evidence_cmd.add_argument("--domains", type=Path, default=None)
    evidence_cmd.set_defaults(handler=_evidence)

    ledger_cmd = sub.add_parser(
        "ledger", help="check that no description holds a number and "
                       "that the ledger is consistent (F10/F11)")
    ledger_cmd.add_argument("--gate", action="store_true",
                            help="promote findings from warning to error")
    ledger_cmd.set_defaults(handler=_ledger)

    fonts_cmd = sub.add_parser(
        "fonts", help="the reference-font manifest and the drop-in contract")
    fonts_actions = fonts_cmd.add_subparsers(dest="fonts_action", required=True)
    fonts_check_cmd = fonts_actions.add_parser(
        "check", help="report every manifest face present / missing / "
                      "checksum-mismatch and what an absence would affect")
    fonts_check_cmd.add_argument(
        "--manifest", type=Path, default=None,
        help="manifest path (default: refdata/fonts.yaml beside the corpus)")
    fonts_check_cmd.add_argument(
        "--all", action="store_true",
        help="list every face, not only the ones that are not in place")
    fonts_check_cmd.add_argument(
        "--expect-absent", default=None, metavar="FACE[,FACE...]",
        help="faces (manifest key or neutral `face-NN` id) whose absence is "
             "arranged rather than a fault — reported "
             "in full, with what it costs, but not fatal: CI cannot hold "
             "the proprietary drop-ins, and their absence is to be "
             "reported, not hidden")
    fonts_check_cmd.set_defaults(handler=_fonts_check)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point; returns a process exit code."""
    args = _parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except (PheneTypeError, KeyError) as error:
        # KeyError is what an unknown renderer name raises out of the registry
        print(f"{args.command}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover - console entry point
    raise SystemExit(main())
