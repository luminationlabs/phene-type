# Observations — the observation tier

## Three files, one tier

`observed.yaml` is the **ledger**: one row per quantity, with its kind, its value (or the population row it reads), its refusal where an agent chose it, and its queue entry.

`bindings.yaml` is the **binding table**: one entry per feature the corpus declares, saying which ledger row that feature reads and how it binds — `from: row(M)` for a declared DOF a genome's `tunables:` channel moves, `seed: row(M)`, `control: row(M)`, `measured: row(M)`, plus `by: class` where the row is class-indexed. It also holds the corpus's audit-only `evidence:` warrants, which steer no geometry, under `claims:`.

`envelopes.yaml` is the **envelope table**: one entry per style parameter `corpus/params.yaml` declares, saying which population row that parameter is judged against — `measure: <row>`, with `proxy: true` where the row is the closest published correlate rather than the quantity and `as: <arithmetic over row(<measure>)>` where the row states the same quantity in other terms, so the band is read in the parameter's own units — or `unobserved: "<probe>"`, the measurement that would give it one. **It carries no number.** Each declaration also wrote out the row's `observed:` and `classes:` ranges, 130 of them, inside `corpus/params.yaml`; every one was exactly the bound row's own min/max, so the range is read from `refdata/wide/verdicts.json` at the point of use and there is nothing left to keep in step.

They are **one tier and are swapped together**: `phene-type` resolves all three beside each other, and a corpus directory carrying its own `observed.yaml` carries its own `bindings.yaml` and `envelopes.yaml` too. Replace the set and the corpus does not change by one character — which is `docs/BOUNDARIES.md` §2.2's whole point.

`bindings.yaml` is GENERATED for this population, by a one-shot that read the pre-migration corpus and rewrote it; a third party writing their own writes it by hand. What holds it honest now is not the generator but the lint: every `dof(name)` in a glyph file must have its entry here, and no glyph file may name a ledger row.

`observed.yaml` is the **observation ledger**: population-relative measurements, neutrals, seeds, controls, and the class-indexed `norm` rows `corpus/params.yaml`'s class tables became. It is the observation tier of the five tiers in [`../docs/BOUNDARIES.md`](../docs/BOUNDARIES.md), the ratified charter.

As BOUNDARIES §5 puts it:

> "a set of opinions based on a small sampling of existing fonts … intended
> to inform and maybe suggest some values for tunables (some of which may
> only apply to a single character), but never really considered part of a
> character's 'DNA'."

## The six row kinds

Every row is typed, and the type says what kind of truth it carries. The normative definitions are `docs/DESCRIPTION-SPEC.md` §6.1; the file's own header comment restates them, and `phene-type ledger` reports the census.

| kind | what it is | where its number comes from | value-checked against |
|---|---|---|---|
| `universal` | a numeric fact every observed face draws (verdict INVARIANT) | `value:` | the bound verdicts artifact |
| `norm` | a class-indexed fact (verdict BANDED), genome-indexed per §1.4 | `columns:` | its class band |
| `control` | the AUTHORED value that renders a measured fact; names its target with `aims_at:` | `derive:`, else `value:` + `pending:`/`reason:` | never — it is a construction input |
| `neutral` | a declared degree of freedom's neutral default | its population row, read at load; else `derive:`; else `value:` + `pending:`/`reason:` | never |
| `seed` | an honest unmeasured value, on the 0.05 grid, carrying `settles:` | `value:` | never — it is flagged, not checked |

Run `phene-type ledger` for the live counts; a number written here would be a number to keep in step, which is the drift this file exists to avoid.

## Where a number comes from

BOUNDARIES §2 rule 7 says it in one line: **a ledger value is read from a population row, computed by a stated expression over rows, or it does not exist.** Three fields carry it, rather than a kind:

* **A `neutral` with no `value:` reads its own population row.** The loader takes that row's mean from the bound verdicts artifact and rounds it to the ledger's precision — **three decimal places**, stated once as `phene_type.model.observations.LEDGER_PRECISION` and destined for the methodology file as `ledger_value_precision`. Nothing about such a row is in this file but its key, so a re-measurement moves it and no one retypes anything.
* **`derive:`** is an expression over population rows — `row(<key>)`, `row(<key>).class(<class key>)`, `+ - * /`, parentheses and numeric literals, parsed by `phene_type.model.expr.parse_arith` and evaluated at load. It is how a control says the arithmetic the retired `provenance:` prose used to describe in words (`row(apostrophe_top_over_cap_height) - row(apostrophe_height_over_cap_height)`), and how a neutral states a frame convention its row does not carry (`-row(g_tail_terminal_over_descender)`, a sign). A row carrying both `derive:` and `value:` is a **discrepancy**: the typed number still steers the geometry and `phene-type ledger` reports `control-derive-disagrees`.
* **A row that still states a number says what is missing.** `pending:` names the probe that would make it computable — a queue entry lint counts down. `reason:` is for the one case no probe can close: the difference is a genome dial, a frame limit or a construction this family has not fixed, and decision 3 puts an override in a **genome**, never here. Neither field is a place to record a preference: each of the rows that carries one carries the measurement that blocked reading its row.
* **`refused:` is where a number an AGENT chose says what stopped it**, and it replaces `provenance:` prose, which is now a **load error**. It is one mapping with exactly three keys:

      refused: {row: <measure>, read: <value>, gate|reason: <what refused it>}

  `row:` names a measure of the bound artifact, or the literal `none` where nothing landed; `read:` is what the population read, or `none`; and exactly one of `gate:` — a bar the tree re-runs, such as a tier bar with its before and after, a probe's own control, or a hygiene error on a build — or `reason:` — a ground no bar states, such as a false derivation, a form no face draws, or `"not yet tried"` — says what stopped it. A `row: none` refusal takes `reason:`, because a gate with no row to run against is not something anyone can re-check.

  It is allowed on **`seed` rows and on `control` rows with no `derive:`**, and is a load error anywhere else: every other row takes its number from the population, and a row the population supplies is its own provenance. `phene-type lint` reports the column `authored N (refused R, untried U)`, and `python tools/describe.py --bindings --feature <f>` prints the refusal at the site that reads it.
* **`correction:`, in `bindings.yaml`, is how a control reaches a GENOME** A control's value is a *family* number: the population measures a fact and the description places a node that renders it, and the two differ by this family's own weight, frame or width table. `derive:` cannot say so — it resolves before any genome exists and must produce ONE number — so the ledger row states the **population's** number with `derive:` and the binding says what this family's is:

      hook_ink_top:
        control: row(f_hook_ink_top)
        correction: 'min(row(f_hook_ink_top_over_x_height),
                     (genome(metrics.ascender) + genome(metrics.overshoot))
                     / genome(metrics.x_height))'
        claim: free

  It is an expression over **three call heads** — `row(<measure>)`, which reaches the bound population exactly as `derive:` does; `genome(<dial path>)`, which reaches one dial of the family being generated; and `ledger(<ledger row>)`, which reaches **another control row's value for this family** — folded by `min`/`max`, and the **only** place it is ever evaluated is `tools/generate_genomes.py`, which states `correction − neutral` as that feature's `tunables:` delta (rule **R6**). The bare word `correction: genome` says the family's value is a genome dial that no arithmetic over the population states, and R5 — a measurement holds a value — sets it, naming the row it would have read and the measurement that holds it. A control with a `correction:` is genome-settable and passes §2.9's admission gate exactly as a `dof()` does.
* **`ledger(<row>)`** is the third head and the only one that makes one ledger row's family value depend on another's. It reads that row's **genome-corrected** value: the row's own neutral, plus whatever this family does to it — an R6 `correction:` of its own, or an R5 override held on its feature — and nothing else. Three rules come with it, all checked when `observed.yaml` and `bindings.yaml` are loaded together:

  1. the argument names a **`kind: control`** row. A seed, a neutral or a measured row has no family value to reach: its number is the population's, which is what `row(<key>)` already says, and the load error says so by naming `row()`;
  2. the graph is **acyclic**, and a cycle is a load error naming the rows it runs through — a ledger row whose value depends on its own is not a value;
  3. the generator evaluates the corrections in **dependency order** (a topological sort over the `ledger()` references), so a row is corrected before anything that reads it.

  A reference to a control with no correction of its own is legal and is the leaf case: that row's family value simply is its ledger value. Nothing in the corpus surface ever sees the head — `parse_expr` does not admit it, and `derive:` does not either, because `derive:` resolves before any genome exists.

There is no kind for a reading over a few named faces: no sample of three is a fact, and every such row was measured over the wide corpus and migrated to its population value. What stands is the gate: **no row of any kind may name a reference face** in `record:`, `refused:` or `degenerate:` — `ledger-names-a-face` is a load-time error.

## The bound artifact is REGENERATED WHOLE

Every row above that reads or derives its number reads it from `refdata/wide/verdicts.json`, the bound verdicts artifact. That file — and its domain sidecar `refdata/wide/domains.json` — is now a **derived file**, written from nothing by one command:

```
python tools/regenerate_evidence.py            # write both artifacts
python tools/regenerate_evidence.py --check    # assert they are the probes'
```

The runner runs every probe in a fixed order stated in one table in its own source (`--order` prints it), collects the rows each `official_run()` returns, and writes both files whole, **sorted by measure name**. Each row keeps the `batch` string its probe stamps it with, which is provenance of *which tool produced it* and nothing else: there is no landing order any more, and no position in the file means anything.

What that retires, on BOUNDARIES §2 rule 7's amendment: the append-only discipline the artifacts have carried throughout — every probe's `--land` append path, the "object-prefix" checks that guarded it, and the tests that asserted each probe's rows sat in one contiguous block. A row exists while a probe produces it and something cites it. Nothing here is kept beside a replacement, and nothing is protected by its position.

For a reader of this file the practical consequence is short: **a ledger row's number is only ever as old as the last run of the probe that measures it**, and `tools/regenerate_evidence.py --check` is what says the tracked artifact still is that.

## Why it lives here and not in `corpus/`

Because it is **not corpus**. The corpus (the corpus tier) is structure — topology, roles, relations, junction kinds, alternates, symmetry, derivations, devices, and the DOF declarations. No number is ever DNA (BOUNDARIES §2.1): the identity claim is *that* B's upper bowl is smaller, which is corpus; the *0.94* is observation, and it is here.

The ledger is **not** a corpus file: it lives outside `corpus/` and outside the corpus freeze hash.

## Separable and swappable

Per BOUNDARIES §2.2, a third party keeping the corpus tier and replacing the observation tier wholesale — their own population, or pure taste — gets a different, equally valid font. `dof(<feature>)` is the interface, and `bindings.yaml` beside this file is what a `dof()` resolves through: the corpus names no row here at all, so a replacement ledger brings its own `bindings.yaml` and the corpus does not change by one character. The third file is there for the same reason one file over: `params.yaml`'s registry declares the style parameters and `envelopes.yaml` says where each has been observed, so a replacement population brings its own envelope table and the registry does not change either. That is what makes this directory a seam rather than a subdirectory: it grows with populations and **shrinks with the language**, since every construct that states structure retires a measurement, while the corpus stays low-churn by design.

A corpus directory that carries its own `observed.yaml` overrides this one (see `src/phene_type/schema/loader.py:ledger_path`), which is how a swap is done without editing the engine. `bindings_path` and `envelopes_path` follow the ledger's two rules exactly, so the three move together or not at all.

## Provenance posture

Published artifacts carry aggregates plus a provenance list, never per-font-per-feature values (BOUNDARIES §3). **No corpus comment names a reference face**: the per-face detail lives in the measurement record, and the rule is a gate rather than a plan — `tests/test_evidence_completion.py::test_ec_no_corpus_comment_names_a_reference_face`.

**This file is under that contract too.** No `record:` prose in the ledger names a reference face per feature; BOUNDARIES §3.2-§3.3 is the rule.
