# PheneType — Test Plan & Evaluation Harness Design

Status: normative for `src/phene_type/evaluate/` and `tests/`, anchored on the measured reference data: the bound population rows in `refdata/wide/verdicts.json`, the replication subset the selection rule picks out of them, and the calibration records in `refdata/metrics/`. Companions: `ARCHITECTURE.md`, `DESCRIPTION-SPEC.md`.

Two kinds of testing live here and must not be confused:

- **Quality gates (a-d)** - is the output good? Scored against the fit set, addressed by role. These produce numbers and specimen sheets.
- **Falsification tests (e-f)** - is the *architecture's promise* true? Renderer-agnostic descriptions, role-attached style, alternate independence, compression. Each states what result would falsify the design.

All evaluation runs on the **compiled OTF** (not internal data structures, except where noted), shaped with HarfBuzz via `uharfbuzz`, rasterized with fontTools pens + pillow/numpy. Judging internal data would let the pipeline lie to itself.

## Running the suite

Three selections, one suite. The markers are registered in `pyproject.toml` and the default `addopts` is `-n auto -m "not release and not slow"`, so the plain command is the fast one.

| command | what it is | cost |
|---|---|---|
| `python -m pytest tests/ -q` | **the default (fast) suite** — everything unmarked: the resolver, the renderers, spacing, the build, the population bands, the publication guards and the face-name gate. No font binary needed. | **1,688 tests, about 7 min** at `-n 4` on the author's machine (2026-11-23, warm probe cache) |
| `python -m pytest tests/ -q -m release` | doc consistency, the API doc against the exports, the provenance-filled checks, the runner's identity. Before publishing, not per change. | 92 tests, ~30 s at `-n 4` |
| `python -m pytest tests/ -q -m slow` | needs reference font binaries on disk (`tools/fetch_fonts.py`), or takes minutes. | 34 tests; the evidence runner alone is ~20 min |
| `python -m pytest tests/ -q -m ""` | everything, markers ignored. | 1,812 in all (two tests carry both markers) |

A test is `slow` because it *skips without a font*, not because it is long: a long test that reads only version-controlled files belongs in the fast suite, which is where the population bands are. A test is `release` because a **document** or the tree's shape moves it, never a letter or a renderer.

## 0. Shared machinery and calibration

- **Rasterization**: glyphs/lines rendered at a scale where the font's own x-height = 512 px for shape work, 256 px for texture work; 4× supersampled, box-downsampled, grayscale in [0,1]. Deterministic: outlines filled directly from CFF charstrings via a fontTools pen — no hinting engine (refdata's own probes used FreeType with hinting and report sub-pixel deltas; ours avoids even that).
- **IoU is soft IoU** on the grayscale rasters: `Σ min(A,B) / Σ max(A,B)` . **HD95** is the 95th percentile over the **union of both directed** outline-sample distance sets (≥ 400 samples per contour), reported in x-height units.
- **Alignment for glyph comparison**: baselines aligned; each glyph translated so its ink bounding box's left edge is at x = 0. Scale is per-font (x-height-matched), never per-glyph.
- **Reference measurements**: `refdata/metrics/`'s per-role profiles (produced by `tools/measure_refs.py` over the replication set, and gitignored: a profile is a per-face reading whatever it is filed under) already provide vertical metrics, stems, contrast, overshoot, per-glyph advances/sidebearings/**ink bboxes**, counter and aperture measures, junction darkness with a naive-union baseline, shaped pair gaps, and kerning probes. Every threshold below cites its measured anchor where one exists. Both remaining M0 measurement debts are now paid: `refdata/metrics/calibration.{json,md}` (shape disagreement) and `refdata/metrics/counter-areas.json` (normalized closed-counter areas, ) plus `refdata/metrics/pair-gaps.{json,md}` (the §c disagreement band — record below).
- **Calibration pairs**: two of the v1 fit set's three faces are **metric clones** (identical advances; kerns within 1 unit): they are two sources for *shape* but ONE design for spacing and kerning. The disagreement band recorded below is therefore always computed from the two **cross-design** pairs — each clone against the third face — combined by taking the smaller disagreement of the two, i.e. the stricter bound, and never from the clone pair itself. The fit set is now the selection rule's replication subset, one medoid per style class, so no two of its members can be clones and the exclusion has nothing left to exclude; the rule stays written here because the **pair-gap** record below is still the v1 set's, and because the exclusion machinery is kept against the day a subset does hold two near-clones. The **shape** record below has been re-measured over the replication set and no longer excludes anything.
- **Bounded correction rule**: a threshold in this document may be relaxed **at most to the measured inter-reference value (per the calibration pairs above), never beyond, and at most once**; every relaxation is recorded here with the measurement that justified it. Thresholds are never tightened silently either — tightening is a recorded edit. In CI without the proprietary fonts no calibration pair exists and thresholds stand exactly as written (no relaxation path).
- **Calibration record (2026-09-14, `refdata/metrics/calibration.{json,md}`, a–z A–Z 0–9, soft IoU at 512 px x-height).** Measured over the **role-addressed replication set** the selection rule chooses (the subset selection rule): **four roles, six cross-design pairs**, per-pair median IoU 0.3492–0.6647, **combined band median IoU 0.7924, min 0.4508 (`J`), median HD95 0.0516, max HD95 0.1395**. It is written by `python -m phene_type.evaluate.calibration` and regenerated byte for byte by `tools/regenerate_all.py` stage (c.2), so this anchor is now a reproduced number rather than a dated one. **Supersedes the 2026-08-29 record** — the v1 drop-in fit set, three faces and two cross-design pairs at median IoU 0.739 and 0.793, combined band 0.808 (min 0.411 at `R`) with a clone pair at median 0.898 / min 0.532 — which measured a **different population**, not the same quantity drifting, and whose tables are archived under `history/refdata/metrics/`. Decision — **no §a threshold is changed by this note**: gates score against the *best-matching* reference, so pairwise disagreement between designs neither of which is imitating the other does not bound an engine free to track one design per glyph, and a re-cut against this wider band would be a signed round of its own. Two consequences are recorded rather than acted on: (1) the new band is **wider** (combined 0.7924 against 0.808), so any relaxation the rule permits is now bounded by the number above; (2) the replication set takes one medoid per style class and therefore has **no clone pair**, so the old relaxation path — "to the clone-pair per-glyph value, the only measured same-design agreement" — has no measurement in this set, and a relaxation that wants a same-design anchor must measure one first. Watch-list from the per-glyph data: caps `J M W Q` and digit `1` diverge most across designs (combined band 0.45–0.63), so M4's min-any-glyph 0.78 will bind there first. Lowercase is still the safe ground: hostile-six combined band 0.73–0.84, lowercase median 0.8311.
- **Calibration record (2026-08-29, `refdata/metrics/pair-gaps.{json,md}`, 70 pairs, measured per §c's own gap definition).** Measured band (per-pair min of the v1 fit set's two cross-design pairs, × x-height): kern-off median 0.0319 / mean 0.0368 / p95 0.0743 / max 0.0795; kern-on 0.0302 / 0.0325 / 0.0712 / 0.0753. Its clone pair: median 0.0113 (ink-only differences; advances identical — the method check). Decision — **M3 kern-off gates (mean ≤ 0.050, max ≤ 0.120) confirmed unchanged** (real headroom); **M4 kerned mean ≤ 0.040 confirmed** (thin headroom, 0.0075). Two recorded cautions: (1) the aspirational targets (mean ≤ 0.025, max ≤ 0.060) sit *inside* the measured band — they mean "match one reference more closely than the references match each other", legitimate for a design-tracking build, not a neutral bar. (2) On §c's M4 kern-pair probe list the band max is **0.1244 > the 0.100 M4 max gate**, driven by `y,` (0.124), `To` (0.110), `Te` (0.103) — the clone pair kerns these hard (`Ta` −227u at 2048 upm) where the third face doesn't (−150u): this is where the M4 gate binds first; the bounded-correction rule caps any future relaxation at the measured 0.124, decision deferred to M4 with these numbers. Method note: one clone-pair face shapes `fi` as a ligature (single-source pairs are excluded from the band), and the clone pair kerns zero lowercase pairs in the running corpus — kern-on headline numbers are nearly inert for it, so the probe list is the meaningful kerned measurement.
- **Population band (2026-09-05, `refdata/wide/population-band.json`, `tools/measure_population_band.py`; `docs/research/EVALUATION-POPULATION.md` §2.3).** The two-pair band above is **SUPERSEDED as the tolerance source** — BOUNDARIES §2 rule 6: a tolerance measured from two pairs drawn from three close cousins is a small hand-picked subset, whatever its rigour. The replacement is the wide corpus's disagreement with *itself*: each of the 75 faces scored by soft IoU against the consensus map built without it (leave-one-out), recorded per glyph as n, median, p05, p95 and nothing per face. (75, not the population's 72: the raster consensus takes the five `consensus-extra` faces and leaves out the two that are measured but never rasterized into a published map — `BOUNDARIES.md` §1.) Measured: median-of-medians **0.4018**, median p05/p95 **0.2568 / 0.4606** (a typical band is ~0.20 wide); faces disagree most on `J W M N U`, all wide or width-variable capitals under ink-left alignment. The band is two-sided by construction and **only the low side is a fault**: the map is the population's mean, so a face at the centre of the space agrees with it better than any member does, and scoring above p95 says "central", not "wrong". Decision — **no threshold in this document is re-cut by this note**; the bounded-correction rule stands and a re-cut over the population is its own recorded decision (design §2.4). The two pair records above stay as the calibration of the *fit test* — the shape record measured over the replication set the rule chooses, the pair-gap record still history against the v1 fit set, which was the one evaluation role that set kept — and since 2026-09-07 even that role is filled by rule: the fit test scores against the replication subset the selection rule chooses (the subset selection rule), so the v1 set holds nothing but the dates on these records.
- **THE RELEASE GATES ARE THE TWO POPULATION TIERS (ratified 2026-09-05).** The note directly above says a re-cut over the population "is its own recorded decision". This is that decision. **Tier 1 and tier 2 gate a release; §a, §b and §c become a labelled FIT TEST** and are judged only on a genome that declares a target face — today exactly one, `reference-fit`. The two tiers are **ratchets**: each bar is the last value the tree actually reached, recorded in `tests/fixtures/population-gates.json`, moved only by `tools/record_population_gates.py`, and asserted by `tests/test_population_gates.py`. So no threshold in the release gates is a number anybody chose — which is what the bounded-correction rule above was built to approximate and, being anchored on two pairs of three cousins, could not. The rule itself is **not repealed**: it still governs the fit test's own thresholds, and those thresholds are still enforced where they are enforced today. They just no longer decide whether the project ships. The full statement is §"The two tier gates" below; nothing above this bullet is rewritten.
- **THE FIT TEST NOW SCORES AGAINST THE REPLICATION SUBSET (2026-09-07, the subset selection rule).** §a, §b and §c stop scoring against three faces named by history and score against the four the selection rule chooses, one medoid per style class, through the same `api.evaluate(references=...)` seam `tools/eval_serif.py` already used. **Which subset, and why the four and not the eight of `span-8`:** the replication set is the same set every probe guard now measures on, so the tree carries one reference set rather than two; it is one face per class, so §c's design grouping needs no clone rule; and at four it is nearest the three the thresholds were calibrated on, where a best-of-eight would loosen every §a row by giving each glyph twice the chances. **No threshold is changed by this note.**

- **`reference-fit` IS RETIRED (decision of 2026-09-08).** The genome the bullet above and §a/§b/§c below call "a genome that declares a target face, today `reference-fit` alone" no longer ships: generated as its own style class it was byte-identical to `neutral-grotesque`, and on §f4 — the single-face reconstruction exam it existed for — the generated genome scored median raw soft IoU 0.819 against the hand fit's 0.740, so the fit genome no longer earned its place. **No genome declares a target face now**; the fit test scores every shipped genome against the replication subset with no single-face special case. The `reference-fit` row in the table below is left as the historical record of the last measurement taken before retirement.

  What that costs and what it buys, measured on the same builds — the ten shipped OTFs (at the time; eight today) are byte-identical across this change, so every movement below is the target moving, not the type:

  | genome | §a median IoU | §a min | §a max HD95 | §c mean / max | §c kerned mean / max |
  |---|---|---|---|---|---|
  | neutral-grotesque | 0.8711 → **0.8089** | 0.5638 → 0.5628 | 0.1327 → 0.2861 | 0.01606 → **0.01120** / 0.04166 → 0.05214 | 0.01910 → **0.01262** / 0.08793 → **0.06328** |
  | humanist | 0.7369 → **0.7421** | 0.3132 → 0.3133 | 0.2335 → 0.2334 | 0.01887 → **0.01424** / 0.14976 → **0.07999** | 0.02333 → **0.01432** / 0.11385 → **0.06993** |
  | reference-fit | 0.8633 → **0.8095** | 0.5449 → 0.5569 | 0.0907 → 0.1541 | 0.01140 → 0.01213 / 0.05265 → 0.08508 | 0.02123 → **0.01730** / 0.08473 → 0.09061 |
  | test-double-storey | 0.8711 → **0.8089** | 0.3833 → 0.4839 | 0.1806 → 0.2861 | 0.01709 → **0.01177** / 0.10074 → **0.05214** | 0.01995 → **0.01283** / 0.10074 → **0.06328** |
  | test-single-storey | 0.8711 → **0.8089** | 0.5373 → 0.5628 | 0.1731 → 0.2861 | 0.01533 → **0.00949** / 0.04273 → 0.05214 | 0.01932 → **0.01216** / 0.08217 → **0.06328** |

  **§a gets harder and §c gets easier, and both are the same fact.** The v1 fit set was three close cousins of one family; two of the grotesque builds used to clear the §a median because two of the three faces were the design they were built to resemble. Against a set that spans four style classes the best match is further away, so four builds that passed the §a median now fail it (0.8089–0.8095 against 0.86) and the HD95 rows follow. **That is the honest reading of what §a always measured** — closeness to a named family — and it is exactly why EVALUATION-POPULATION §2.3 took the release gates off it. §c moves the other way because a design set that contains a face of the build's own class is a *fairer* set to be nearest to: **three §c failures disappear** — humanist's kern-off max (0.14976 → 0.07999) and kerned max (0.11385 → 0.06993), and test-double-storey's kerned max (0.10074 → 0.06328) — and every genome's mean deviation falls. The one §a row that improves is humanist's median, for the same reason: the set now holds a humanist.

  **Nothing here is relaxed to make a number pass.** The thresholds stand as written, the failures are recorded as failures, and the release gates (§"The two tier gates") are untouched — tier 1's and tier 2's ratchets re-checked at `no change: every recorded bar is exactly where it was`.

  **One §a row is knowingly left half-cut**, because cutting it is a measurement round and not a rename: the M2 counter-area gate compares our closed-counter areas against the mean in `refdata/metrics/counter-areas.json`, and that file is still the v1 fit set's. So §a's IoU rows are scored against the replication set while §a's counter row is scored against the old three. It is stated here rather than fixed quietly: the file is a per-face table that the artifact ledger already counts as debt, and re-measuring it moves a gate that two shipped genomes currently fail on `a`.

- **Licensing**: the population's two drop-in faces are measure-only (`refdata/LICENSE-NOTES.md`, ARCHITECTURE §11); tests touching the font files are marked `requires_proprietary_refs` and skip when absent. The tracked JSON aggregates keep every numeric gate runnable in CI; the open faces the manifest's fetch tools retrieve keep at least one full reference font always available.

Threshold tiers: each gate defines **pass** (hard CI gate at the milestone that owns it) and where useful **target** (aspirational, reported not enforced). *(For §a–§d that sentence now describes the fit test's tiers, not the release's; the release's two gates are the section immediately below. Note added 2026-09-05.)*

## The two tier gates — the release gates (ratified 2026-09-05)

`docs/research/EVALUATION-POPULATION.md` §2.2 and §2.3 built the two tiers and §2.4 left the re-cut for later. This is the re-cut. Both gates are per genome, or per genome × renderer; **no number here is ever "the engine's"**, and both are ratchets against a record rather than against a chosen bar.

**The record.** `tests/fixtures/population-gates.json` — per genome the headline with its two counts and the named outliers; per genome/renderer the inside-envelope median, the below-band count and what the run was measured over — with the date and the commit it was taken at. It is written **only** by `tools/record_population_gates.py`, which recomputes every value, rewrites the file and prints what moved and which way. `--check` writes nothing and exits 1 if the tree would lower any recorded bar, which is how CI runs it; with no wide fonts on disk it says so, skips tier 2 and still checks tier 1.

**Tier 1 — per shipped genome, renderer-free.** The resolved skeleton against the population's measure rows (§2.2). Two assertions:

| # | assertion | why it is not a chosen number |
|---|---|---|
| 1 | the headline — the share of adapted INVARIANT + BANDED measures the skeleton lands inside — is **≥ the last recorded value** | it is the last value the tree reached; compared as the ratio of two integer counts, so no tolerance is involved anywhere in tier 1 |
| 2 | the set of **named outliers does not grow** | a measure that was inside the population and is now outside is a regression whatever the headline did; a *resolved* outlier passes and is recorded away, which tightens the bar behind it |

It reads only the installed verdict artifacts, so it runs on a clean clone and in CI with no font present at all.

**Tier 2 — per shipped genome × ink renderer.** The pair's ink against the population's consensus map, banded by the population's own leave-one-out disagreement (§2.3, and the Population-band bullet in §0). Two assertions:

| # | assertion | why it is not a chosen number |
|---|---|---|
| 1 | glyphs scoring **below the population's p05 = 0** | p05 is where the population's disagreement with itself ends; a glyph under it is one the population would not own |
| 2 | the median inside-envelope share is **≥ the last recorded value** | the ratchet again, to the fourth decimal the record is written to |

*Decision, 2026-10-01 — the first time the record was lowered.* The arch became two quadrants (ARCHITECTURE §5.3, decision 28 resolved) and the tier-2 median inside-envelope share on `neutral-grotesque` and `test-double-storey` read 0.7439 against the recorded 0.7469. The median glyph at rank 50 is the n itself, so the bar was the n's own score against the whole-population mean map; six glyphs moved (U, u and r rose, m, n and h fell by a hundredth or less) and the class-map median rose 0.8728 → 0.8734. The 0.7469 had been recorded two days earlier on a cap U that read as a V and an n whose crown turned in one spike — shapes the eye rejects that sat inside the band — so the record took the tree's value with this reason beside it, by a decision of that date. The rule stands: a lowered bar is reverted, not argued; this one moved by a decision taken on the numbers and the picture, not on the tree's say-so. What the round led to is the eye check below: a check that can fail, before the next dial is solved against a single column.

*Decision, 2026-11-23 — tier 1, `demo-contrast` only.* The `contrast` axis began gearing `weights.contrast` (the demo's o reads 0.82 → 0.52 thin over thick against the population's 0.520 at t = 0.8), and the demo's tier-1 headline read 69/76 (0.9079) against the recorded 70/76 (0.9211): newly outside are `A_foot_gap_over_ink_width`, `B_belly_counter_bottom_over_cap_height`, `B_counter_counter_top_over_cap_height` and `R_counter_top_over_cap_height`, while `B_counter_counter_bottom_over_cap_height`, `B_upper_foot_over_ink_height` and `g_counter_counter_top_over_x_height` resolved and its tier-2 median rose 0.7411 → 0.7492. The demo is the axis's far setting, judged by tier 1 against the plain grotesque's envelopes, so a heavier thick-thin split moving four counter and foot readings off that band is the axis doing its work; the change was signed off on these numbers and the record took the tree's value with this reason. No other genome's record moved.

*Decision, 2026-11-23 — tier 2, `humanist` and `test-single-storey`.* `spine.slope` began reading the spine's CENTRELINE direction at its middle (`s_spine_centreline_angle_deg`, `tools/measure_spine_tangent.py`), the quantity the inflection's `tangent:` names, in place of the ink runs' middles, which lean seven or eight degrees steeper on the population; every build now lands inside its class's sd on both the S's and the s's row, where none did, and the S stops reading as a Z. Two tier-2 medians fell: humanist/grotesque 0.7390 → 0.7368 (the s's inside share 0.742 → 0.738 and the tilde's 0.724 → 0.716 cross under the median, while the soft IoU of all four moved glyphs rises) and test-single-storey/grotesque 0.7412 → 0.7399 (the S 0.741 → 0.718). Tier 1 did not move on any genome. The change was signed off on these numbers, including that the `contrast` axis no longer drives the spine's slope, and the record took the tree's value with this reason. No other genome's record moved.

*Decision, 2026-11-23 — tier 2, `humanist`; the s's spine-slope reading on `neutral-grotesque`.* A spine's waist began carrying the stem (`render/grotesque.py` `_spine_waists`, ARCHITECTURE §7.2's spine row): the bare weight law read the waist at its own shallow tangent and, at the `contrast` axis's far setting, drew the spine at 0.61 stems under bowls of one -- the stress reversed -- where the population's spine is never lighter than about a stem (`S_spine_over_lc_stem` 0.97-1.40 over the 78 faces) and heavier the more contrasted the face. S, s and dollar moved on every grotesque-renderer build (and the demo's tilde by a hair); every build's spine rows moved towards its class. humanist/grotesque's median inside-envelope fell 0.7425 → 0.7417: the s's inside share 0.7376 → 0.7293 crosses under the median as the heavier spine spills past the envelope, while soft IoU rises on all three moved glyphs (S 0.5247 → 0.5327, s 0.558 → 0.5693, dollar 0.4903 → 0.4955) and the median soft IoU holds at 0.4431. With it the neutral grotesque's s reads its spine centreline at 162.24, 1.10 sd steep of its class (163.1, 0.75 sd, before): the heavier middle leans the thinned ink's medial axis. Tier 1 did not move; no glyph fell below band. The change was signed off on these numbers: the record took the tree's value and the s reading is held as a ratchet (`tests/test_spine_tangent.py`'s `ACCEPTED`) with this reason. No other genome's record moved.

*Decision, 2026-11-24 — the S's spine dial-back tolerance, and tier 2 `demo-contrast` (a rise).* A stroke drawn from another glyph's declaration began reading its roles' shape-stage style where it was declared (`resolver/resolve.py` `_declared_frame_environment`), so the S -- the s redrawn at cap height -- and the dollar's welded spine take the s's `spine.tension` (bound to `s_spine_exponent` through `kappa`) instead of the cap frame's unmeasured 0.88. Every S's bowls read as full as its s's (neutral grotesque S 2.23 against s 2.30, where 0.88 drew 3.4). The S's centreline then reads its slope dial back 0.93 degrees off at -30 against the 0.7 `tests/test_spine_tangent.py` gave it; the s, now the same curve, reads 0.52 there and carries 1.4. Decided on those numbers: one tolerance for one curve, the S takes the s's 1.4. Tier 1 did not move; demo-contrast/grotesque's median inside-envelope ROSE 0.7492 → 0.7535 (the S 0.728 → 0.767) and the record moved with it; no other genome's record moved and no glyph fell below band.

*Decision, 2026-11-24 -- the B's tangential fork, held as a ratchet; tier 1 on four builds and tier 2 `humanist` (rises).* The B's bowls came to share one waist bar (DESCRIPTION-SPEC §3.3): the upper bowl lands on the lower's waist at a new `branch` node, `waist.fork`, and every build's B reads one bar (`B_waist_thickness_ratio` 1.46-1.67 -> 1.00, every class 0.99-1.01). The fork is tangential, so section b's window there holds one bar's ink (coverage 0.60) against a denominator read on the lower bowl's curve (0.68): it reads 0.8814 (neutral-grotesque, test-single-storey, test-double-storey), 0.8585 (humanist) and 0.7006 (demo-contrast) under the `branch` band's 0.95 floor. The change landed on those numbers with each reading held as an ACCEPTED RATCHET -- it may come closer to the band and never move further from it (`tests/test_grotesque.py`, `TANGENTIAL_FORK_ACCEPTED`); the branch band was not widened, and a band for tangential forks measured on the population is queued (PLAN). With the eye's floor half a bar above the waist's centreline where it stood a bar and a half, the two counter-floor outliers (`B_counter_counter_bottom`, `B_upper_foot`) resolve on four builds -- neutral-grotesque 0.9211 -> 0.9474, humanist and test-single-storey 0.8816 -> 0.9079, test-double-storey 0.9342 -> 0.9605 -- and humanist/grotesque's median inside-envelope rises 0.7417 -> 0.7476 (the B 0.736 -> 0.752); demo-contrast's tier 1 holds 0.9079. The attach-band adapter reads the eye's floor where it read the upper bowl's own stem node, which is gone. The record moved with the tree; no glyph fell below band.

*Decision, 2026-11-24 -- the nine's own tier-2 reading, a fall in one glyph.* The nine's tail came to turn under from its side's own extreme (`nine@arc_widest`, bound to `nine_outer_extreme_v_over_ink_height`) at its row-read bottom column (`arc_bottom`, bound to `nine_arc_bottom_over_ink_width`), and every build's nine reads its widest point, side upright, tail turn and bottom column inside its class's sd, where the widest point stood more than a class sd low on the four grotesque-class builds. The nine's own inside-envelope share fell 0.673 -> 0.672 (neutral-grotesque, test-single-storey, test-double-storey) and 0.697 -> 0.695 (demo-contrast), the humanist rising 0.729 -> 0.731; its soft IoU rose on every build. Tier 1 did not move on any build, outliers identical; every tier-2 median held and no recorded bar moved. The pair landed on those numbers, accepting that fall and no other. No glyph fell below band. The nine's second waypoint is one structural line, so the humanist's selection reads 1798 and the corpus line budget, which keeps the 22 lines the transform-alternate test letters add over it, would read 1820 against its 1819 cap; on that number the cap was raised 1819 -> 1820 by sign-off (`schema/validate.py` `BUDGET_TOTAL_DEFAULTS`, 2026-11-24).

*Decision, 2026-11-26 -- the join-nick fixes, small falls in many glyphs.* `tools/measure_join_nick.py` reads a nick (a step, or a dent cornered on both sides, an eighth of a stem long or shorter) where the population draws none. Three renderer fixes clear most of the builds' nicks, and each lowers a few glyphs' own tier-2 readings by at most about 0.001; all three landed on the numbers, accepting those falls and no tier-1 fall, no tier-2 median fall and no other loosened bar. (1) `_split_cubic`'s first half is the curve (the counter barbs in d, p and the at sign's inner a go): about a dozen glyphs fall 0.0001-0.0003 in soft IoU or inside-envelope (neutral grotesque p soft IoU 0.4000 -> 0.3998, inside 0.7562 -> 0.7561; humanist b d e h n p q u Q Y; demo-contrast B q at), and the pinned out-of-band h.spring junction reads 0.9457 -> 0.9454 -- the approved reading. (2) A junction no edge passes through, whose two members run straight on, is one stroke continuing: the y's kink goes (y soft IoU 0.4045 -> 0.4074, inside 0.6132 -> 0.6149 on the grotesque builds), and the humanist's y inside-envelope falls 0.7615 -> 0.7603 (its soft IoU rising 0.4712 -> 0.4751) and its at sign's 0.3787 -> 0.3778. Every tier-2 median held; tier 1 did not move; no glyph fell below band. (The nick fill, also approved with its bridge capped at a quarter stem, did not land with these: on the builds it made then, the population's own bowl-branch reader (tests/test_bowl_branches.py) found one meeting where it found two on b, d, p and q, so those eight sites went unread. It landed after the bowl's entry, on 2026-11-27, below.)

*Decisions, 2026-11-26 and 2026-11-27 -- the bowl's entry into its stem, its falls held as accepted ratchets.* A band bowl now crosses its stem's edge at the band (`b_bowl_entry_v_over_x_height`), cut from the ring the stem stands in for, and runs on to the stem's axis; it is `$bowl.entry_weight` thick there, eased back over `$bowl.entry_reach`, and its counter leaves the stem along it (`tools/measure_bowl_entry.py`). Every b d p q join row lands in its class on all five builds; b and p rise in tier 2 everywhere and the humanist's d and q rise. It landed on the numbers (decisions of 2026-11-26 and 2026-11-27) with these readings held, each free to come back toward its prior value and never to move further (`tests/test_bowl_entry.py` `ACCEPTED`, `tests/test_grotesque.py` `ENTRY_SITE_ACCEPTED`): tier 2, soft IoU / inside-envelope before -> after -- d 0.6281 -> 0.6153 / 0.8995 -> 0.8733 and q 0.6291 -> 0.6151 / 0.9013 -> 0.8731 on the neutral grotesque and both test builds, demo-contrast d inside 0.8893 -> 0.8714 and q 0.8910 -> 0.8705 (their soft IoU rising); the single-storey g 0.4588 -> 0.4531 / 0.6958 -> 0.6811 (neutral grotesque, test-single-storey), demo-contrast g inside 0.7096 -> 0.7029; the double-storey a soft IoU 0.5861 -> 0.5708 (neutral grotesque, test-double-storey), humanist 0.4764 -> 0.4599 / 0.6232 -> 0.6146, demo-contrast 0.5629 -> 0.5519 / 0.7748 -> 0.7718. Section b's junction window, centred on the declared node, now sees the stem and the bowl's thin entry where the node has moved above the crossing: the single-storey g's bowl.foot / bowl.top 1.068 -> 0.878 (neutral grotesque, test-single-storey; 0.8784 / 0.8775), about 1.04 -> 0.861 on demo-contrast (0.8609 / 0.8605), the single-storey a's 1.076 -> 0.878 (test-single-storey; 0.8780 / 0.8777), under the branch floor of 0.95; the double-storey a's spur.root 1.2006 -> 1.2850 (neutral grotesque, test-double-storey), 1.1600 -> 1.2895 (demo-contrast), over the tee's 1.25, its stem reference window no longer holding the bowl's merged ink (that junction is gone since 2026-11-29, below, and its ratchet with it). No band was widened; a section-b window read where the strokes actually meet is queued (PLAN). Every tier-2 median held or rose; tier 1 did not move; no glyph fell below band.

*Decision, 2026-11-27 -- the quarter-stem nick fill, two held ratchets lowered.* With the bowl's entry landed the b d p q joins are spurs, so the fill approved on 2026-11-26 (two corners of opposite hand closer than an eighth of a stem are a step, bridged from the convex corner no further than a quarter stem) keeps every bowl-branch site: tests/test_bowl_branches.py reads all nine, inside its band, and section b's readings do not move. It clears the double-storey a's foot step (`a_outline_nick_over_lc_stem` 0.0136 -> 0.0012 neutral grotesque and test-double-storey, 0.0155 -> 0.0013 demo-contrast, 0.0050 -> 0.0007 humanist). It landed on the numbers, lowering exactly two held values to its readings: the double-storey a's inside-envelope on demo-contrast 0.7718 -> 0.7713 and on the humanist 0.6146 -> 0.6145. Every other glyph moved 0.0004 or less; every tier-2 median held (the humanist's inside-envelope rises 0.7476 -> 0.7478); tier 1 did not move; no glyph fell below band.

*Decision, 2026-11-29 -- the a's foot spur stands on the baseline, three held floors lowered.* The double-storey a's spur leaves the stem's foot as a corner, as L's arm leaves its heel, so its lower edge lies on the baseline with the stem's end at every weight; before, it rooted part-way up the stem at a fixed height (`a_spur_control`, 0.05) and its lower edge sank below the stem's foot as the weight rose and floated above it as the weight fell. Only the a moved, on the four double-storey builds. Tier 2, renderer grotesque, seed 7, soft IoU / inside-envelope before -> after: demo-contrast 0.5519 -> 0.5515 / 0.7713 -> 0.7713, the humanist 0.4600 -> 0.4597 / 0.6145 -> 0.6140, the neutral grotesque and test-double-storey rising 0.5708 -> 0.5709 / 0.7617 -> 0.7624. It landed on the numbers, lowering exactly three held floors in `tests/test_bowl_entry.py` `ACCEPTED` to those readings: demo-contrast's a soft IoU 0.5519 -> 0.5515, the humanist's a soft IoU 0.4599 -> 0.4597 and inside-envelope 0.6145 -> 0.6140. The spur's tee (`spur.root`) is gone, and with it its section-b ratchet in `tests/test_grotesque.py` `ENTRY_SITE_ACCEPTED`: the corner the spur now leaves from (`stem.foot`, a joint) reads inside its band, 0.9651 on the neutral grotesque and test-double-storey, 0.9085 on demo-contrast, 0.9369 on the humanist (0.38 -- 1.25; each genome's own seed).

*Decision, 2026-11-30 -- the j's tail ends level with its own bottom, its own readings falling.* The j's tail end stands on the left limit, `level()` with the tail's own bottom, and a waypoint level with the arc's end beside it is the arc's horizontal extreme (`curves._extreme_tangents`); the freedom `tail_descent` and its ledger row `j_tail_terminal_over_descender` went. Before, the end was built as the arc's side extreme and pulled inboard half a stroke, so the last quadrant was narrower than the half-weight and the inner rail folded into a slot. Only the j moved, on all fourteen builds. Tier 2, renderer grotesque, seed 7, soft IoU / inside-envelope before -> after: demo-contrast 0.3699 -> 0.3602 / 0.7469 -> 0.7383 and the humanist 0.3690 -> 0.3591 / 0.6792 -> 0.6689, both falling; the neutral grotesque and both test builds 0.3749 -> 0.3728 / 0.7413 -> 0.7468, soft IoU falling and inside-envelope rising. No recorded bar fell: the tier-2 median inside-envelope rose on three builds (neutral grotesque and test-double-storey 0.7439 -> 0.7467, test-single-storey 0.7399 -> 0.7426) and `tests/fixtures/population-gates.json` was ratcheted to them; tier 1 did not move; no held floor names the j. It landed on the prototype's numbers (2026-11-30), accepting the j's own falls.

*Decision, 2026-11-30 -- the k's arm ends inboard of the right limit, its reach past the population's.* The k's arm ends one lattice step inboard of the right limit at the x-height (`arm.end: {h: inboard(right), v: top}`), the structure the cap K already has; the freedom `arm_angle` went and `k_arm_angle_deg` stays consumed as an audit claim on `arm.end`. Across the 72 population faces the arm's reach over the leg's is steady (mean 0.949, sd 0.026; the grotesque class 0.955, 0.923 -- 0.973) while the angle is not, and in the two families measured at more than one width the reach moves by at most 0.006 while the angle moves up to 6 degrees with the width. Re-measured on our builds (renderer grotesque, seed 7, rightmost ink in the top and bottom 15 % of the x-height): 0.771 -> 0.998 on the neutral grotesque, 0.729 -> 0.998 on the humanist, 0.759 -> 0.998 on demo-contrast -- at the population's own maximum (0.998, one geometric face) and past every grotesque face. Only the k moved, on all fourteen builds; its tier 2 (soft IoU / inside-envelope) rises on every genome: neutral grotesque and both test builds 0.3351 / 0.7677 -> 0.3719 / 0.8067, humanist 0.3443 / 0.7861 -> 0.3851 / 0.8236, demo-contrast 0.3275 / 0.7849 -> 0.3645 / 0.8298; no recorded bar moved. It landed on the prototype's numbers (2026-11-30), with the reach past the class held as known and a measured reach row queued (PLAN, the k's arm reach).

*Decision, 2026-12-02 -- the arc solver keeps natural legs that already solve a join; tier 2 lowered on three pairs by the j.* `geometry.solve_legs` keeps a span's natural legs (the leg factor times the distances from each endpoint to the corner where its tangent lines meet) when they already give both curvatures the join asks for; otherwise it takes the first root its scan brackets, as before. Where two adjacent quadrants mirror each other their natural curvatures are equal, the shared target is each one's own, and the first root was a short leg against a long one that bent the span out of its arc; that case is fixed, and spurious first roots where the natural legs are not exact (the 5's tail, the 3's ends, the bowl joins of a, b, d, p, q and B) are knowingly left, the root nearest the natural legs being held for its own change. 126 charstrings moved (renderers monoline and grotesque, seed 7, fourteen builds), by at most 4.1 units: D J O Q e f j o y, the figures 0 6 8 9 and % ? on the grotesque-class builds, g on test-double-storey, U on both serif drafts; the humanist did not move. The o's shipped curvature step mean fell 1.242 -> 0.534 per stem. Tier 1 did not move on any genome and no glyph fell below band; every held reading is unchanged. Tier 2 (renderer grotesque, seed 7), soft IoU / inside-envelope before -> after, on the neutral grotesque and both test builds: e 0.7180 -> 0.7194 / 0.8484 -> 0.8494, zero 0.5388 -> 0.5419 / 0.7865 -> 0.7901, six 0.5833 -> 0.5836 / 0.8077 -> 0.8089, question 0.3672 -> 0.3679 / 0.6085 -> 0.6092, y 0.4074 -> 0.4081 / 0.6149 -> 0.6156, O 0.4877 -> 0.4887 / 0.6152 -> 0.6151, D 0.3491 -> 0.3496 / 0.5934 -> 0.5935, Q 0.4337 -> 0.4342 / 0.6013 -> 0.6011, eight 0.6043 -> 0.6047 / 0.8536 -> 0.8532, o 0.7375 -> 0.7378 / 0.9346 -> 0.9344, percent 0.3754 -> 0.3756 / 0.3742 -> 0.3736, J 0.2485 / 0.1990 -> 0.1986, f 0.6211 -> 0.6209 / 0.8883 -> 0.8877, nine 0.4744 -> 0.4741 / 0.6721 -> 0.6718, j 0.3728 / 0.7468 -> 0.7464 (and on test-double-storey g 0.4651 -> 0.4658 / 0.7084 -> 0.7093); on demo-contrast e 0.6504 -> 0.6485 / 0.8186 -> 0.8150, o 0.7240 -> 0.7218 / 0.9331 -> 0.9314, eight 0.6019 -> 0.6011 / 0.8830 -> 0.8811, zero 0.5410 -> 0.5426 / 0.7871 -> 0.7895, the rest within 0.002. The median inside-envelope fell on three pairs, carried by the j alone, one of the two glyphs that define the median there: neutral-grotesque and test-double-storey 0.7508 -> 0.7506 (the median was the mean of the j, 0.7468, and the R, 0.7547; the j falls under the n, 0.7465, which takes its place), test-single-storey 0.7467 -> 0.7465 (the j and the n, 0.7465); demo-contrast (0.7623) and the humanist (0.7493) held. The change landed on these numbers, lowering exactly those three recorded medians to the tree's readings (`tests/fixtures/population-gates.json`). The double-storey g's loop now turns in a sharper corner on test-double-storey (3.9 units); it is queued (PLAN). Readings taken on the tree at 0798621 and read again, the same, on the tree at c458e15.

*Decision, 2026-12-02 -- the r's arm is cut where its crown's quadrant, continued, meets the right limit; the r's own tier-2 reading falls.* The arm's end leaves its height to `solve` on a `tangent: onward` end (DESCRIPTION-SPEC §3.1): the quadrant beyond the crown keeps the springing quadrant's two semi-axes and the end stands where it reaches the right limit, where before it stood on the limit at a hand-set height as its arc's own extreme and was cut on the horizontal. Direct readings (`tools/measure_hook_reach.py`, the seed-queue and notch probes; renderer grotesque, seed 7), before -> after against the class mean (sd): neutral-grotesque and demo-contrast, grotesque class -- end heading -71.5 -> -10.0 (-15.4, 13.7), cut face 1.0 -> 90.0 (83.9, 9.4), late turn 0.665 -> 0.220 (0.271, 0.159), end height 0.877 -> 0.945 (0.943, 0.022), crown column 0.773 -> 0.806 (0.813, 0.106), all in band; drop 0.174 -> 0.1505 (0.172, 0.014), out, held. Humanist, humanist class -- end heading -69.3 -> -12.9 (-19.9, 14.3), late turn 0.500 -> 0.153 (0.304, 0.154), end height 0.873 -> 0.938 (0.965, 0.036), crown column 0.746 -> 0.777 (0.768, 0.118), drop 0.174 -> 0.160 (0.175, 0.016), in band; cut face 0.1 -> 89.46 (73.9, 14.9), held. Only the r moved, on all fourteen builds. Tier 2, soft IoU / inside-envelope before -> after: the r on the neutral grotesque, both test builds and demo-contrast 0.4170 -> 0.4132 / 0.9072 -> 0.9053, on the humanist 0.4205 -> 0.4184 / 0.9045 -> 0.9028. Tier 1 did not move; every tier-2 median held; no glyph fell below band. It landed on these numbers, accepting the r's own fall; the drop and the humanist cut face are held in `tests/test_r_arm.py`.

*Decision, 2026-12-02 -- the single-storey g's tail turns off its stem where its class turns it; three held readings lowered.* The g's `turn` node stands on the stem at the depth the population turns its tail (`g@turn_depth`, the row-read neutral `g_tail_turn_over_descender` from `tools/measure_g_tail.py`; the grotesque class's -0.111 descenders), where before it stood level with the tail's end, 0.323 descenders below the baseline. Read with the probe's own instrument (renderer grotesque, seed 7), before -> after against the grotesque class (mean, sd): the turn 0.321 -> -0.135 on the neutral grotesque and test-single-storey, 0.296 -> -0.144 on demo-contrast (-0.111, 0.148); the outer edge's inset at half depth 0.030 -> 0.124 and 0.027 -> 0.119 (0.111, 0.015). Only the single-storey g moved, on the ten builds that draw it. Lowered to what the new drawing reads: the g's tier 2 (`tests/test_bowl_entry.py`), soft IoU / inside-envelope 0.4531 / 0.6811 -> 0.4452 / 0.6695 on the neutral grotesque and test-single-storey, demo-contrast's inside-envelope 0.7029 -> 0.6896; section b's branch-junction holds (`tests/test_grotesque.py` ENTRY_SITE_ACCEPTED, each genome's own seed), `g.bowl.foot` 0.8784 -> 0.8493 and `g.bowl.top` 0.8775 -> 0.8484 on the neutral grotesque and test-single-storey, 0.8609 -> 0.8498 and 0.8605 -> 0.8489 on demo-contrast, under the branch floor of 0.95 before and after. The g's tangent junction `g.turn` reads 1.0336 -> 1.0705 (demo-contrast 1.1430 -> 1.1705), inside the grotesque tangent band 0.93 - 1.21. Tier 1 and every recorded tier-2 median held; no other held reading moved.

**Above p95 is never a failure** (§2.3 decision 1): the map is the population's *mean*, so a face near the centre of the space agrees with it better than the members it was averaged from do. `glyphs_above_band` is recorded and reported, and gates nothing.

*Note added 2026-09-07 — the class reading is REPORT-ONLY and gates nothing (`docs/research/EVALUATION-POPULATION.md` §4.5).* Tier 2 now also reports each pair against **the faces of the genome's own declared class alone** — its own consensus map, its own envelope membership and its own leave-one-out band (`refdata/wide/population-band-classes.json`, written by `tools/measure_population_band.py --by-class`; `population-band.json` is byte-identical and unmoved). It is reported **beside** the population columns and changes none of them: the two assertions above still read `glyphs_below_band` and `median_inside_envelope` over the whole 75-face population, and `tools/record_population_gates.py` records no class number (a test asserts it). The question it answers is J-HOOK §9 item 1 — whether a genome that lands on its own class's mean on a FREE quantity should be scored as missing the population's centre — and the measurement says the class map does **not** excuse that build: the humanist J drops from soft IoU 0.1267 (inside the population band) to 0.0571 (**below** its own class's p05), with `missed consensus` 100 % against both maps. A glyph is therefore a finding only when it misses **both** bands (`below-both`, 0/78 in all five shipped genomes today); below the population's while inside its class's is recorded as `class-explained` (also 0). Three of the four classes are under 21 faces, so their p05/p95 are interpolated past the extreme face rather than witnessed by one — every class row and page says `thin`. Making it a gate is a separate, unmade decision; §4.5 lists what it would take.

**Exemptions, both inherited rather than invented.** `monoline` is exempt from tier 2 for the reason §a exempts M1 from IoU — a centreline proof cannot overlap ink — and the record states the exemption rather than merely omitting the pair, so it can be audited. `serif` is a registered renderer with no *shipped* genome (the two are under `genomes/draft/`; `docs/STATUS.md` §*Where things stand* records the round that built it), so no serif pair is recorded; the tool takes `--renderer` and records one the day a serif genome ships.

**What this does not do.** It changes no threshold in §a–§d, deletes nothing, and moves no build: the ten shipped OTFs are untouched by a measurement change. It also does not repeal the bounded-correction rule, which still governs the fit test's thresholds.

## The eye check — a person's sign-off on every shipped build (2026-10-05)

The two tier gates score agreement with the population's mean map, and on 2026-09-27 both rose on a cap U that read as a V (d8e2bfa): a shape the eye rejects can sit inside a band. So a release also needs a person to have LOOKED. `tools/specimen_signoff.py` writes one sheet per shipped build — every glyph on its metric lines in codepoint order, and text strips set with the build's own sidebearings and kerning (the arches beside the rounds, the figures, the diagonals, the brackets and symbols) — and `--sign` records, per build, the charstring digest of the outlines on the sheet, who signed and when (`tests/fixtures/specimen-signoff.json`). `tests/test_specimen_signoff.py` is a `release` test and fails for every build whose tracked digest (`build-digests.json`, verified against the tree by the runner's stage (f)) is not the signed one, so any outline change to a shipped build leaves the release red until someone has looked at the new sheet. Scope is the pairs tier 2 records; a serif genome joins the day it ships. The sign-off is a statement a person makes: the tool refuses to sign a sheet not written from the current outlines on that machine, and never signs on its own.

## a. Per-glyph shape quality vs references

**THIS SECTION IS THE FIT TEST (2026-09-05).** Ratified with the two tier gates above: §a scores our ink against three hand-picked cousins, so BOUNDARIES §2 rule 6 lets it judge exactly one thing — a genome that declares a target face, today `reference-fit` alone. It is still computed, still reported and still labelled for every genome; its thresholds below **no longer gate a release** (tier 2 does), and nothing in the section is rewritten.

For each glyph and each reference font, at matched x-height:

- **soft IoU**, computed twice: *raw*, and *width-normalized* (our glyph scaled horizontally so ink widths match — separates proportion error from shape error; note the ink-referenced frame plus the measured `widths` table makes systematic width error a genome bug, not a frame bug).
- **HD95** and HDmax as defined in §0.

Score per glyph = best across the three references (we target the *class*). The §a aggregate gates (median/min/max rows below) are computed over the **letter set a–z**; punctuation (period, comma) is scored and reported but does not gate — a comma is not a letterform benchmark (M3 scoping; the evaluator change is on the M3 code-fix list — *a list that was never written down anywhere; the change landed with the punctuation round below. Note added 2026-09-03*).

**The punctuation authoring work grows the scored set and NOT the gated one.**  Fourteen marks join the corpus and each is scored against whichever of the three references carries its codepoint — coverage goes 62 scored glyphs to 76 — while `gates_shape_aggregate` still counts alphanumerics alone, so the gated denominator is 62 before and after by construction.  That is deliberate and it is the reason the round could report honestly: a set of marks the references disagree about far more than they disagree about letters cannot be allowed to move a median that gates.  The new marks' scores are reported in their own table with their own median, so a regression in the letters cannot hide behind a changed denominator and a weak new mark cannot be averaged away.  The three primaries carry every one of the fourteen codepoints, so no mark is scored against fewer than three references.

**§c's sidebearing check does grow its denominator, and its mean moves with it**: the new marks are inside its gate (neutral-grotesque 0.01853 → 0.02165 against a 0.06 gate) but they are looser than the letters, and the parenthesis carries the round's largest single deviation (0.104).  §c's PAIR-GAP numbers are unmoved to five places in every genome, because that probe's pair list is letters. Internal-coherence backstop (a set that matches one reference's n but another's o piecewise): §d's rhythm/texture gates — named here as the coherence backstop .

| metric | pass | target |
|---|---|---|
| median raw IoU over glyph set | ≥ 0.86 (M4) / ≥ 0.80 (M2, hostile six) | ≥ 0.90 |
| minimum raw IoU, any glyph | ≥ 0.72 (M2, hostile six) / ≥ 0.78 (M4), tiered | ≥ 0.84 |
| median width-normalized IoU | ≥ 0.88 (M4) | ≥ 0.92 |
| median HD95 | ≤ 0.040 × x_height (M4) | ≤ 0.025 |
| | *(M4 renderer round: the evaluator's default tier is now `gates.M4_THRESHOLDS`, which enforces all five rows above; M2's tier is kept as `gates.M2_THRESHOLDS` for the earlier milestone's acceptance run.)* | |
| max HD95, any glyph | ≤ 0.080 × x_height | ≤ 0.050 |

Structural sanity checks with measured anchors (hard gates from M2 on):

- **n counter top / x-height ∈ [0.86, 0.88]** — the tightest agreement in the whole reference set (measured 0.865–0.878; refdata §4 calls it a strong constraint). Watch item (M1 defect 7): the *resolver skeleton* places the counter top near 0.851 — the band is a gate on rendered **ink** (the junction fillet and taper lift it), owned by the grotesque renderer at M2; a skeleton reading below band is not a failure.
- o outer width / x-height ∈ [0.90, 0.95] (measured 0.912–0.937); o outer w:h ∈ [0.86, 0.91] (measured 0.875–0.896).
- Overshoot: round tops exceed x-height by `overshoot ± 2` units; flat tops exactly at x-height ± 1 (ink-referenced frame).

Monoline renders (M1) are exempt from IoU/Hausdorff (a skeleton proof cannot match a grotesque); they are gated by the strengthened identity checks (§f0 — no longer vacuous for n/s; ) and human specimen review.

## b. Junction density

**THIS SECTION IS THE FIT TEST (2026-09-05).** Its bands are measured off the same three faces §a scores against, so it is judged as a fit test on a genome that declares a target face — today `reference-fit` alone. Reported for every genome, and its bands **no longer gate a release**; the release gates are the two tiers above. Not rewritten: the junction probe is the sharpest naive-vs-professional signal the project has and the bands stay exactly as measured.

Junctions are where parametric systems clot or starve — and the measured data says it is the clearest naive-vs-professional signal there is (refdata §2).

**Probe** (aligned with the reference measurement so the measured anchors apply directly): mean ink coverage in a **1.5-stem square window** centered on the junction's centerline position — and **stem is the glyph's own stem** (M4 renderer round, closed 2026-08-30): since the genome carries a separate `weights.cap_stem` (measured 94.7 pm against the lowercase 87.9), one number for the whole set measured every lowercase junction through a cap-sized window 8 % too wide in both directions, which moved x's crossing from the 1.355 the M3 round recorded to 1.404 — outside the band — with no change to the outline. That window coverage is divided by the coverage of the same window centered on the **through-stroke** (degree-2 kinds: see *Two-stroke junctions* below) at the point of that stroke farthest from any junction or terminal, and where possible at least one window diagonal clear of both. Both windows are normalized by the fraction of their area inside the glyph's vertical ink band `[min ink y − overshoot, max ink y]`. A junction within half a window of its stroke's end uses the half-window on the stroke side.

**Bands** (measured anchors: professional branch joints 1.11–1.16 mean across n/m/h/u; naive boolean union 1.33–1.34, refdata §2; professional *corner* probes measured at M2 — e's bar/bowl corner reads **0.773 / 0.798 / 0.839** over the v1 fit set, all below the old 0.95 floor, which was therefore provably wrong for degree-2 kinds; ):

| junction kind | pass range | target | rationale |
|---|---|---|---|
| branch, tee | 0.95 – 1.25 | ≈ 1.15 | the measured professional band ±; joins read slightly darker, never blobby |
| corner, tangent | per class (below) | — | **Superseded 2026-12-02 by the measured per-class bands under *Two-stroke junctions*; this row is the PREVIOUS band, still held by the structures the population probe does not read.** a degree-2 turn legitimately reads *lighter* than its stroke. **M4 renderer round (closed 2026-08-30): the floor is respecified from a second measured geometry.** 0.75 came from an *L*-corner (e's bar into its bowl: 0.773 / 0.798 / 0.839 over the v1 fit set), where the probe window is empty on one side. At the digit 3's **waist**, where two bowls meet and the window is empty on *both* sides of the pinch, the same probe on the same references reads **0.388 – 0.550** — so 0.75 was never a corner floor, it was an L-corner floor. The floor is the measured minimum across both geometries (0.388 → 0.38); ours reads 0.432 at that waist, inside the reference spread. |
| cross, confluence | 0.95 – 1.385 | — | four limbs legitimately carry more ink; upper bound relaxed 1.35 → 1.385 at M3 closure per the §0 bounded-correction rule — the measured reference crossings span 1.326 – 1.384, so 1.35 was stricter than the professional band (ours reads 1.355, at the reference mean) |
| apex, vertex | per class (below) | — | **Superseded 2026-12-02 as the row above.** The previous band 0.80 – 1.40 (deep cuts legitimately lighten; points darken) is held by the unread structures. |

**Multi-junction windows**: when another junction of the same glyph lies inside a probe window (the band bowl's two nodes, bowl.top and bowl.foot on the a and the single-storey g, stand inside each other's windows — the band attaches over less than a window's height), the probe reports `window_overlap: true` and gates against the cross/confluence band 0.95 – 1.385: the window genuinely contains extra limbs' ink, the same reason cross/confluence get the wider band. This is a disclosure, not a loophole — the naive-union failure signature below still applies.

**Two-stroke junctions (2026-12-02).** A junction of exactly two strokes -- a joint, a tangent, a vertex, an apex -- has no through-stroke. Its reference is the **mean of the two strokes' plain runs**, each read on the outline's **ridge** (the glyph thinned to a one-pixel ridge, `src/phene_type/evaluate/ridge.py`) at the stroke's ridge point farthest from the ridge's own nodes: its free ends carried to the ink's edge, its meetings, its sharp bends and the glyph's other two-stroke junctions. The window stays centred on the junction's node. The build is held to its **own style class's band** (the genome's `style_class`), for each kind:

| class | joint | tangent | vertex | apex | hard cap |
|---|---|---|---|---|---|
| sans/grotesque | 0.58 – 1.55 | 0.93 – 1.21 | 0.64 – 1.44 | 1.00 – 1.63 | 1.63 |
| sans/humanist | 0.56 – 1.52 | 0.82 – 1.23 | 0.51 – 1.34 | 0.73 – 1.64 | 1.64 |
| sans/geometric | 0.54 – 1.50 | 0.89 – 1.15 | 0.62 – 1.30 | 0.77 – 1.54 | 1.54 |
| serif | 0.50 – 1.78 | 0.45 – 1.62 | 0.65 – 1.32 | 0.89 – 1.86 | 1.86 |
| (no class named) | 0.50 – 1.78 | 0.60 – 1.43 | 0.58 – 1.38 | 0.84 – 1.76 | 1.78 |

*Where the numbers come from, and how to repeat them.* `tools/measure_two_stroke_junctions.py` (batch `two-stroke-junctions`, its METHOD pre-registered and amended three times on 2026-12-02, each amendment committed before the population read it governs) reads this window at 45 two-stroke sites named by structure on the 72 faces, the site located on the face's ridge without a description -- where two straight runs' fitted centrelines cross (carried along the bisector onto the ink where a tip is cut short of the crossing), where a stem's ridge leaves its line, or the ridge point nearest a point of the ink box on a smooth run -- and reads the reference under four rules on the same face. It was validated on our own builds first (every declared junction it names located, corners within 0.1 stem and turns within 0.5 of the node, the window within 0.03 of this section's). The rule is the one under which each kind's readings are tightest, by the pre-registered criterion: summed pooled coefficient of variation 0.449 under the mean against 0.523 (heavier), 0.591 (straight) and 0.602 (longer, this section's previous rule). A kind's band for a class is the lowest (mean − 2 sd) to the highest (mean + 2 sd) over the kind's site rows read on that class, clipped to the class's observed range and rounded outward; every class clears the class bar (n ≥ max(8, half its faces) per site row) at every kind. The hard cap for a two-stroke junction is its class's highest ceiling, so it never cuts a measured band. `python tools/measure_two_stroke_junctions.py` reproduces the sidecar, `--check` the replication set; the bands are its rows in `refdata/wide/verdicts.json`.

*What the rule still depends on.* Under the mean, a kind's readings still fall as a face's contrast rises at joints (Pearson r −0.32 with `o_contrast_h_over_v`) and at tangents (r −0.21), not at vertices (+0.10) or apexes (+0.05); the per-class bands carry that dependence.

*Structures the population does not read* keep this section's previous band and previous reference (the longer stroke, on the centreline), because that band was set on that reference: the 3's waist, the comma's and semicolon's dot foot, the brace cusps, the 2's shoulder, the a's spur, the M's top corners, the B's, D's, P's and R's bowl-to-stem corners (located 0.10 – 0.14 stem off the node, the bowl's thin run being placed flush with the metric line), the e's bar end, the l's turn and the G's jaw foot (`junctions.PRIOR_STRUCTURES`). A two-stroke junction whose ridge does not split into two arms at its node is read the same way. Each such reading reports `band_source: "prior"`.

**Denominator fallbacks**: a degree-2 junction has no through-stroke — the reference window falls back to the **longest member edge**. When the required one-window-diagonal clearance from all junctions and terminals is unsatisfiable on that stroke (a's short lower stem), the probe uses the **farthest available point** and reports `reference_full_clearance: false` alongside the ratio.

**Failure signature**: any **degree-3** junction at **≥ 1.30** is flagged as the naive-boolean-union signature (the measured naive value; it means the renderer is not tapering). The flag is degree-3 only, as written — M3 measurement confirmed that **no professional face clears 1.30 at a cross**: the references' own x-crossings probe at **1.326 – 1.384** over the measured sample (the cross anchor; four limbs in one window legitimately read that dark, which is what the 0.95–1.385 cross band already says). Hard cap anywhere: 1.40 for degree ≤ 3 and for overlapped windows, 1.45 for cross/confluence.

The same probe runs on the references' analogous junctions (already measured for n m h u; extended heuristically for e's tee) and is reported alongside.

## c. Spacing quality

**THIS SECTION IS THE FIT TEST (2026-09-05)** — with the population reading beside it already landed. Its deviation thresholds are measured against the three-face fit set, so they judge a genome that declares a target face, today `reference-fit` alone, and **no longer gate a release**. The population half of §c is not the fit test and is not superseded: `refdata/wide/population-pairgaps.json` bands every pair against 75 real faces (`docs/research/EVALUATION-POPULATION.md` §4.3), and unlike tier 2 **both** sides are findings there — a gap looser than every face is as much a defect as one tighter. It is reported, not yet ratcheted; a spacing ratchet is its own recorded decision and would join `tests/fixtures/population-gates.json` when it is taken.

Test corpus shaped with uharfbuzz at upm scale, kerning off for M3 / on for M4: `hamburgevons`, `minimum`, `nnnnnn`, `oooooo`, `nonono`, the pangrams `sphinx of black quartz judge my vow`, `how vexingly quick daft zebras jump`, `the five boxing wizards jump quickly`, control strings `nn no on oo nono anon`, and the M4 kern-pair list `va av vo ov wa aw ya ay ta to r. r, y. y,` plus cap pairs `AV AT AY LT PA TA Ta Te To Tr Ty VA Va Vo WA We Yo` (the measured probe set; refdata §6).

Metric: for every adjacent glyph pair in the shaped stream, the **pair gap** = minimum horizontal ink distance between the left glyph's right EdgeProfile and the right glyph's left EdgeProfile across their vertical overlap within the spacing band, normalized by x-height. **Spacing comparisons score against DESIGNS, not faces**: the comparison target is the smallest deviation over the designs present, and a metric-clone pair counts once (§0). Under the v1 fit set that collapsed three faces to two designs; under the replication subset the selection rule now chooses — one medoid per style class — no two members can be clones, so every role is its own design and the collapse is inert (re-cut 2026-09-07, the subset selection rule).

**Measurement band (M4 spacing round; comparability note, no threshold changed).** ARCHITECTURE §9's spacing *engine* now samples each glyph over its own frame's band (x-height or cap height). This gate's *measurement* band is deliberately left as the single `genome.spacing.band × x_height` band it has always been: it is applied identically to our font and to every reference, the reference numbers in `refdata/metrics/pair-gaps.json` were measured with it, and a per-frame measurement band would change what the recorded disagreement band means. What the x-height band cannot see is already covered by this section's own hard requirement of no negative pair gap **over the full ink extent** — the check that actually catches cap arms and descenders. The thresholds in the table below are unchanged; no bounded correction (§0) is claimed or used.

| metric | pass (M3, no kern) | pass (M4, kerned) | target |
|---|---|---|---|
| mean pair-gap deviation | ≤ 0.050 × x_height | ≤ 0.040 | ≤ 0.025 |
| max pair-gap deviation | ≤ 0.120 × x_height | ≤ 0.100 | ≤ 0.060 |
| sidebearing check: per-glyph lsb+rsb vs reference class means | ≤ 0.06 × x_height mean abs dev | same | ≤ 0.04 |

Measured structural bands the engine must land in (hard gates at M3; from refdata §5, spanning the two designs):

- n sidebearing / stem ∈ [0.70, 0.90] (measured 0.73–0.88)
- o lsb / n lsb ∈ [0.42, 0.68] (measured 0.45–0.66)
- n-o gap / n-n gap ∈ [0.70, 0.85] (measured 0.72–0.83)
- o-o gap / n-n gap ∈ [0.50, 0.68] (measured 0.52–0.66)
- n-n ink gap ∈ [0.24, 0.30] × x_height (measured 0.248–0.283)

Also asserted structurally: no negative pair gap (collision) anywhere in the corpus at default tracking; kern values within `genome.kerning.max` (0.12 em — sized from the measured −0.111 em strongest class). And of the kerning itself (`tests/test_kerning.py`): the gap a kern corrects is read over every row both glyphs draw on, not only this section's band, so no kern brings two extremes that share a row closer than the sidebearings' target — a `T` before an ascender (`T|h`, `T|l`) earns no kern while `T|o` keeps its own (2026-11-30).

## d. Rhythm / texture

On shaped strings `nnnnnnnn`, `minimum minimum`, `hummingbird earthlings` rasterized at 256 px x-height:

- **Stem interval regularity**: vertical-stem x-positions detected as peaks of the column-density profile (density > 70% of max over the x-height band); successive intervals collected; coefficient of variation computed. Pass: CV(ours) ≤ 1.15 × max(CV over references) on `minimum`; ≤ 1.25 × on the mixed strings.
- **n-n stem pitch sanity** (measured 556 and 591 pm over the two reference designs): our shaped n-n stem interval ∈ [545, 600] per-mille of em.
- **Evenness of color**: sliding 1-em window over the pangram lines, mean ink density per window; pass: std/mean of window densities ≤ 1.20 × the worst reference's value on the same text.

## e. Determinism

Falsifies: "resolver and pipeline are deterministic and seedable" (ARCHITECTURE §6).

1. Same machine, two runs, same `(corpus, genome, seed)` → **byte-identical OTF** (sha256). Timestamps fixed via `SOURCE_DATE_EPOCH` default.
2. Resolver JSON dump (canonical serialization of every ResolvedGlyph, sorted keys, 1e-6-rounded floats) byte-identical across runs *and* across macOS / Linux CI. If skia-pathops output differs across platforms, the OTF check relaxes to post-rounding outline equality and the relaxation is recorded here.
3. Changing `seed` with no stochastic features enabled (all of v0) → byte-identical output. (A difference means hidden nondeterminism is consuming the seed.)
4. Glyph build order shuffled at the driver level → identical OTF.

## f. Description-language falsification tests

### f0. Identity checks (strengthened per )

Ground truth per glyph is its `identity.yaml` row: counter counts **by type** (closed / open / aperture), role multiset, **terminal count**, **inflection count** (DESCRIPTION-SPEC §7). Verification, per renderer:

- **Closed counters**: enclosed background components of the rendered raster (8-connectivity, minus the outer sea) = `closed`.
- **Open + aperture counters**: close every mouth with its resolved `mouth_chord` (from ResolvedGlyph — between the two mouth terminals for a two-mouth `open` counter; terminal-to-throat for `aperture`; for a single-mouth `open` counter such as g's tail, from the mouth terminal to the first node along the boundary walk where an out-of-bounds edge attaches — M1 ledger 15), then re-count: enclosed components = `closed + open + aperture`. This makes f0 non-vacuous for n (0 closed, 1 open) and s (0 closed, 2 apertures) — a blob or a bar fails.
- **Terminals** (monoline renders): endpoints of the morphological skeleton = `terminals`. **Inflections** (monoline): sign changes of the skeleton path's curvature = `inflections` (s must have exactly 1).

f0 must pass for every glyph, every renderer, every genome built in a milestone.

### f1. Renderer divergence

Falsifies: "descriptions are renderer-agnostic."

- The full corpus is rendered by BOTH `monoline` and `grotesque` renderers from the *same resolver output*. Both must succeed for every glyph (a renderer exception on any letter is a language defect by definition) and both must pass f0.
- API-level: the resolver's signature is `(corpus, genome, seed)` — no renderer identity reaches it; `ResolvedGlyph` serialized with `renderer_params` stripped is identical whichever renderer the driver was configured for.

### f2. Style-swap coherence

Falsifies: "style attaches to roles, not letters" and "same description, different genomes → different designs."

- Build with `neutral-grotesque` and `humanist` (written `humanist-sketch` until 2026-09-03; the sketch was completed and shipped under the shorter name, and `humanist-sketch.yaml` does not exist). Assert the corpus directory hash is identical before/after both builds.
- **Skeleton measurements on monoline builds**: n's branch point on the skeleton must sit at each genome's spring (via-opposite frame; ±0.03 v); u's at `1 − spring` ±0.03 (the B4 rule, tested); the skeleton's arch departure angle at the branch = `$shoulder.entry_angle` ± 3°.
- **Raster measurements on grotesque builds**: the aperture throat is normatively a *centerline* metric (DESCRIPTION-SPEC §5.1; M1 ledger 13), so ink throats are compared as a ratio (refdata §4 method: narrowest white throat of the outer contour) against the ratio of `openness`, within ±10% relative — **conditional on no clamp warning** for that aperture (DESCRIPTION-SPEC §5.1.4). Absolute ink-throat values are reported, not gated. **(M5 correction) The ratio is taken with the lever ISOLATED, not between the two genomes.** The published between-genome form confounds `openness` with everything else a second genome changes: measured, a's ink throat moves ×1.481 from neutral to humanist where their `openness` ratio is 1.25, because the *authored neutral* throat itself moves with the width, the bowl squareness and the stroke weight — a 1.307 centerline ratio before ink is subtracted. Isolated the way §f5's causal tests isolate theirs — the humanist genome against itself with the dial pulled to 1.25 (since 2026-11-23 the genome ships at the identity; the 1.25 is the test's lever, no longer a style value) — the unclamped apertures (a, e, six, nine, at) land at 1.315 / 1.282 / 1.325 / 1.361 / 1.189 with s, S and $ clamped, and the humanist's a and e are checked more open than the grotesque's on the built ink rather than by comparing dials. The between-genome values are reported, not gated. Terminal cut plane orientation on s.start within ±4° of the resolved cut reference (vertical under `auto`; ); arch apex stroke thickness = `taper × stem` ± 6%.
- The humanist build must move all four §9 observables (DESCRIPTION-SPEC) in the humanist direction simultaneously; any observable moving the wrong way falsifies role-attachment.

### f3. Alternate independence

Falsifies: "alternates are local; alternate conflicts are explicit."

Both toggles rest on a precondition that is now itself a test: the two alternate-coverage genomes must differ from `neutral-grotesque` in `alternates` and in nothing else. The M4 rounds had left both on the pre-M4 spine and without `cap_stem` / `cap_roles`, which would have made every byte comparison below meaningless; M5 re-synced them and pinned it.

- **Toggle 1 (moves g only)**: from neutral (`a: double_storey, g: single_storey`) to `g: double_storey` (legal: the strong constraint fires only from `a: single_storey`; the weak g→a constraint is satisfied since a is double). Assert: every glyph except g byte-identical in the compiled OTF (charstrings and hmtx); g passes f0 under its `double_storey` row.
- **Toggle 2 (moves a only)**: from neutral to `a: single_storey` + `g: single_storey` (g already single — only a changes). Assert: every glyph except a byte-identical; a passes f0 under `single_storey`.
- **Constraint violation**: `{a: single_storey, g: double_storey}` must fail the build with `story-coherence-a-g` in the error. **(M5 correction) The weak-path warning cannot be asserted on `{a: double_storey, g: double_storey}`:** that selection *satisfies* `story-coherence-g-a`, whose `implies` is exactly `a: double_storey`, so it emits nothing at all; and `{a: single_storey, g: double_storey}`, the only selection that fires the weak rule, fires the strong rule at the same time and never reaches a warning-only state. A test written to the old wording would pass vacuously forever. The weak path is asserted instead on M5's `tail-coherence-l-y`, whose `{l: tailed, y: straight_tail}` region warns and builds; the vacuity of the old example is itself asserted, so it cannot quietly come back.
- Spacing of unrelated pairs (`no`, `mi`) unchanged across toggles.

### f4. Reconstruction

Falsifies: "the vocabulary + genome can describe real professional designs, not just its own aesthetic."

- **Single-face reconstruction (scored)**: with the corpus **frozen**, fit a genome (hand-tuned or optimized — touching only genome numbers, which now include the open widths table and measured-anchored role params) to the refdata profile of **one target face** — the grotesque of the v1 fit set when the exam was run and scored; whether it retargets to the grotesque representative the selection rule names, or retires because a generated grotesque genome is the same claim with a better warrant, is an open question. Gate: the a-z build under this genome scores median raw soft-IoU ≥ 0.86 against that one face specifically. Failure localizes: if no genome reaches it while f5 passes, the *language* is missing an axis — the finding must name the missing role parameter.
- **Humanist sketch (directional)**: the `humanist` build must satisfy f2's directional assertions and pass f0 — no IoU gate, explicitly sketch-level. *(The reason there was no IoU gate — that the reference set held no humanist face — stopped being true on 2026-09-07: the replication set carries a humanist representative. Whether §f4's gate now extends to this build is a decision, not a consequence, and it is not taken here.)*

> **THE EXAM'S TARGET IS A ROLE, AND THE GENOME IS NOT YET RE-FIT TO IT
> (2026-09-07, the subset selection rule).** The tool is generalised and
> renamed: it takes `--role`, defaults to the fit set's grotesque
> representative, and reads that role's measured profile. The exam is
> otherwise untouched — one face, alone, raw soft IoU, no best-of-N, the same
> `CORPUS_FREEZE` / `LEDGER_FREEZE` — but the face is now the selection rule's
> answer instead of history's.
>
> **`reference-fit` was fitted to a different face, and it shows.** Scored
> unchanged against the new target it reads **median raw IoU 0.7336 against
> the 0.86 gate** (it passed against the face it was fitted to). That is not
> a regression in the build — the build is byte-identical — it is the exam
> pointed somewhere else. The re-fit is a round of its own: the ruler half is
> already measurable (`fit_reference.py measure` reads the target's x-height
> 546, cap 728, overshoot 7 and contrast 0.88 where the shipped genome
> carries 519 / 716 / 12 / 0.80, and a whole new widths table), and the
> sweep half moves ten thousand builds and would move this genome's tier rows
> in `tests/fixtures/population-gates.json`. Doing the ruler half alone would
> leave a genome fitted to neither face, which is worse than either, so
> **nothing was changed**: `reference-fit`'s ten builds are byte-identical
> across step C and the exam is recorded as failing until the re-fit lands.

> **THE RE-FIT NEVER LANDED; THE GENOME WAS RETIRED INSTEAD (decision of
> 2026-09-08).** Regenerated as its own style class it turned out
> byte-identical to `neutral-grotesque`, and on this exam the generated
> genome scored median raw soft IoU 0.819 against the hand fit's 0.740
> recorded above — so the fit genome no longer earned its place.
> `genomes/shipped/reference-fit.yaml` and `tools/fit_reference.py` are both
> gone; §f4 is no longer a single-face special case (see §h's test
> inventory table).

### f5. Compression

Falsifies: "shared anatomy is described once and styled once."

- **Corpus linter**: n m h r u each contain ≥ 1 edge with role `shoulder`; every branch node that roots an arch writes its position as `$shoulder.spring` (never a literal — and under the B4 via-opposite rule this is the *same* reference in n and u); no local squareness-like or tension-like numbers exist anywhere (they are not expressible — the linter asserts no such field parses).
- **Causal tests** (families per the role table, ARCHITECTURE §7.2):
  - `$shoulder.spring` −0.10 → measured skeleton spring distance (from each arch's via-opposite extreme) changes by 0.10 ± 0.02 on ALL of n m h r u; no bowl/spine/crossbar measurement changes beyond raster noise.
  - `$bowl.squareness` +0.20 → mid-curve fullness changes together on o b d p q, the bowls of a and g, **and g's loops and tails (the documented aliases)**; n's arch and s's spine unchanged.
  - `$spine.tension` −0.10 → s changes; **g's link does NOT** (isolation is structural since M2: the link is an `arc` in the bowl curvature family, so no spine parameter reaches it; `link.tension` was retired with it — , ).
- **Budget** (the simplicity score): the DESCRIPTION-SPEC §10.6 counting rule and caps (≤ 44 per lowercase alternate, o ≤ 8, Σ defaults ≤ 720), enforced by `phene-type validate`.
  > **The CAPS moved; the RULE did not** (note added 2026-09-03). What
  > `phene-type validate` enforces today is `src/phene_type/schema/validate.py`:
  > **`BUDGET_PER_ALTERNATE = 45`**, **`BUDGET_ROUND_LETTER = 8`**, and
  > **`BUDGET_TOTAL_DEFAULTS = 1401` over the whole 79-glyph corpus**, not
  > over the 26 lowercase defaults. The shipped total is **1361** and the
  > corpus maximum is `question` at 45. The worked six measure n 20 / o 5 /
  > s 24 / e 29 / a 36 / g 29 now: the letters grew as their numbers left
  > them for the observation ledger, which is the trade v2.1 made.
  > DESCRIPTION-SPEC §10 item 6 carries the same correction, and the code
  > is the arbiter. **This is the first gate a new-glyph author meets, so
  > the stale figures were the most expensive drift in this document.**

### f14. `offset()` — the displacement from a symmetry axis

Falsifies: *"a style DOF on a mirrored axis is one declaration with two images, and its dial means what its name says."*  Implemented in `tests/test_offset_and_along.py`.

- **F14a — the reflection identity.**  For every `offset()` on a reflected axis, over all four shipped genomes (2026-09-08: was five before `reference-fit`'s retirement) and a swept set of deltas (`{−0.20, −0.05, 0, +0.05, +0.20}`), the resolved node and its generated image satisfy `p + p′ = 2c` to 1e-9.  Components listed in an `overrides:` entry are exempt **by name**, not by silence — and the test asserts the corpus has none rather than assuming it.  *This is the property the construct exists to guarantee, and a guarantee without a test is a claim.*
- **F14b — the sense of the dial is pinned.**  `vertex_spread: +0.05` produces v1 0.200 / v2 0.800 and a vertex gap of 426.00 u under neutral-grotesque, 444.00 under humanist. (2026-09-08: `reference-fit` retired by decision, BOUNDARIES §2 rule 7 §3.E; it read 424.20.) Asserted numerically, so no refactor can silently invert the dial: this is the test that would catch the *coordinate* reading shipped under the *displacement* reading's name.
- **F14c — the crossing and frame rules fire, and are two rules.** `vertex_spread: −0.30` raises `offset-crosses-axis`; `+0.30` raises `offset-leaves-frame`; both degenerate boundaries (±0.25) resolve.  On the real corpus, not a fixture, because both are reachable by a genome a user could write.
- **F14d — the parse and static refusals**, on fixtures: `toward: centre`; a token on the wrong axis; nesting; a bare number; a `$role.param`; a missing `toward:`; no symmetry in scope; an unreflected axis; a frame-limit axis.
- **F14e — the census sees it.**  `envelopes.declarations()` and `phene-type lint`'s tunable column agree, and both reach a tunable nested in an `offset()` *and* in a scaled ref's `times:`.  This one **failed before the fix**: the shipped tree read 32 and 30 (decision ledger 65).
- **F14f — byte identity at adoption.**  All four OTFs `cmp`-identical at `--seed 7` (2026-09-08: was five before `reference-fit`'s retirement), and per-genome: w's vertices resolve to exactly 0.25 / 0.75 of the ink width in every shipped genome.
- **F14g — prose round-trip.**  w's rendered prose names the **side** ("to the left of the centre line") and the dial and its neutral; `describe --counts` TOTAL stays 0.

### f15. `along()` — an endpoint on its own edge's carrier

Falsifies: *"a terminal that continues its own limb is derived from the limb, not written down beside it."*  Implemented in `tests/test_offset_and_along.py`, except F15c which replaces an existing test in `tests/test_falsification.py`.

- **F15a — the derivation reproduces the retired fact.**  `tail.end.h` resolves to 0.325 of the width and to 156.000 / 162.500 font units under neutral-grotesque / humanist. (2026-09-08: `reference-fit` retired by decision, BOUNDARIES §2 rule 7 §3.E; it read 155.350.) Asserted with the numbers, because they are the whole content of the deleted `y_straight_tail_cut` row.
- **F15b — the affine claim.**  Solving the carrier in font units and solving it in the description frame then mapping give the same point to 1e-9, in every genome.  The claim y.yaml used to make in a comment, made mechanical.
- **F15c — the M5 test regains the ability to fail.**  The predecessor (`test_m5_the_straight_tail_y_is_the_leg_continued`) asserted the leg's centreline points were collinear; under `along()` that **cannot** fail, because the point is constructed on the carrier, and a claim that cannot fail is not a claim.  Replaced by `test_the_straight_tail_y_follows_its_own_carrier`: move a carrier point (`ne` walks in to the centre line), and the terminal follows it exactly; apply the **same** move to the older description and the crotch ends up 0.129 of the span off its own leg — six times the validator's tolerance, and a `non-collinear-through` error.  The new test therefore fails on the old description and passes on the new one, which is the direction that proves it tests something.
- **F15d — the five static refusals**, on fixtures: non-endpoint; an arc; one other fixed point (and a *numeric* `angle:` does not help, while a cardinal one does); both axes; with `camber:`; an unknown edge.  Plus: `on-self-edge` is asserted still unconditional.
- **F15e — the carrier ordering is normative.**  `carrier_keys` returns `[crotch, ne]`, the two parameterizations are pinned as *hex floats* (`0x1.4cccccccccccdp-2` against `0x1.4ccccccccccccp-2`), and reversing the edge's own sense does not reverse the carrier.
- **F15f — byte identity at adoption.**  No shipped genome selects `straight_tail`, so the four OTFs cannot move (2026-09-08: was five before `reference-fit`'s retirement); the M5 *alternate* geometry is compared instead, as the SHA-256 of the canonical resolved dump of the whole corpus under each M5 genome, against a copy carrying the older description.  Identical in all three.
- **F15g — prose round-trip.**  y/straight_tail's prose names the leg it continues and the depth it is taken at; the census reports one fewer ledger row.

### f17. `springs:` / `departs:` — a member's own direction at a meeting

Falsifies: *"the language names the meeting and not the arrival."* Implemented in `tests/test_springs_and_ports.py` (f17 here).

> **Note, 2026-09-10.** Every claim below stands and every one of them
> is spelled differently. `springs: {at: X, from: H, by: tangent}` is
> `meets: {at: X, host: H, tangent: true}`; `springs:` with a role-param `by:`
> adds `angle:` beside it; `departs: {at: X, by: $r.p}` is
> `meets: {at: X, host: H, angle: $r.p}` — one block, because the two were
> always one construct with two readings and differed only in what the angle
> was measured from (ARCHITECTURE §5.1). The finding codes
> moved with it (`springs-unknown-node` → `meets-unknown-node`,
> `-unknown-parent` → `-unknown-host`, `-parent-is-self` → `-host-is-self`,
> `departs-not-a-joint` → `meets-angle-not-a-joint`, `springs-cycle` →
> `meets-tangent-cycle`), the census columns became a `meets:` census by seat,
> and **two refusals retired with the mechanisms they kept apart**:
> `springs-on-a-confluence` (there is no `confluence` kind) and
> `springs-and-departs` (there is one tangent statement per block). F16d's
> confluence half is now an assertion of that absence in
> `tests/test_tail_departures.py`.

- **F16a — the departure is what the declaration says.**  On a nine fixture carrying `springs: {at: join, from: loop, by: tangent}`, the resolved junction's loop member and sweep member agree to **1e-6 degrees** in all four genomes (2026-09-08: was five before `reference-fit`'s retirement).  Asserted on a fixture, because no shipped description adopts `springs:`.
- **F16b — the sense is pinned numerically.**  A non-zero departure turns **away** from the member's first interior constraint: at `by: $shoulder.entry_angle` (18) the sweep's start tangent is exactly 18.0° off the loop's.  This is the test that catches a silently flipped rotation, and it is also the pin on the one place the language-gaps record §2.3's prose and §2.4's arithmetic disagree.
- **F16c — `by: tangent` is not the same as no `springs:`.**  The shipped nine leaves its loop 2.4423° off tangent; the field closes exactly that and nothing else.  A construct whose presence changes nothing is not running.
- **F16d — the static and parse refusals**, on fixtures: an unknown node; a terminal; an unknown or self parent; a `line`; a bare number; a `tunable(...)`.  The `confluence` and `tee` refusals are asserted against the rule's own source so the two kinds cannot drift from the message naming them.
- **F16e — the degree gate is untouched.**  `_JUNCTION_DEGREE` is asserted literally, and RENDER-FEEDBACK's pin still holds: nine's `join` declared `tangent` still raises `degree-mismatch`.  The pin's blocker is being routed around, not removed, and the pin proves it.
- **F16f — the cycle case.**  Two arcs each springing from the other at one node raise `springs-cycle`.
- **F16g — landed unadopted.**  No shipped edge carries `springs:` and `lint` reports `springs 0`.  nine and six are **refused on measurement**.
  > **ADOPTED SINCE (note added 2026-09-03).** `phene-type lint` reports
  > `1 springs`: `corpus/lowercase/y.yaml` carries
  > `springs: {at: crotch, from: up, by: tangent}`, landed by the
  > rendered-set observation round (2026-09-03) to make the y's tail an extension of its right
  > side with **zero numbers**. nine's and six's refusals stand as
  > recorded — they were refused on measurement, not on expressibility.
  > The adoption also **narrowed** an earlier blanket refusal
  > of `springs:` at a confluence to confluences of **degree 2**; y's crotch is
  > degree 3. The landing gate above is kept as what was proved.
- **F16h — prose round-trip.**  The template names the parent, the junction and the amount; `describe --counts` TOTAL stays 0.
- **F20a — five declares its corner departure** at `$bowl.joint_departure`, and the census sees it (`departs 1`).
- **F20b — the departure is EXECUTED.**  five's bowl leaves its shoulder at 10.0° ± 0.5 off the horizontal cardinal, measured on the resolved centreline.  This is also the pin under the language-gaps record: the base direction is the constructor's own cardinal and is named in no file, so a constructor change must turn a test red rather than silently re-base every declared departure.
- **F20c/d — the boundary between the two halves**: `departs:` at a non-corner raises `departs-not-a-corner`, and on a `line` `departs-not-an-arc`.
- **F20e — the amount is a registry parameter**, `type: degrees`, `stage: shape`, and the description carries no digit.
- **F20f — prose round-trip**, TOTAL 0.

### f18. `ports:` / `as:` — a device port that becomes a junction

Falsifies: *"a device has no way to say 'this port becomes a junction in the consumer'."*  Proven on a fixture corpus in which period exports its dot and comma instantiates it; no shipped glyph adopts.

- **F17b — the port-junction is load-bearing.**  With the line, the fixture validates clean; **without it, `validate` reports exactly `{missing-junction}`**.  The test that proves the construct is doing work is the test that removes it.
- **F17c — the gate is not weakened**, through the EXISTING code path: a wrong kind is `degree-mismatch`; a junction on a degree-1 port is `junction-on-terminal`.
- **F17e — a port-junction is not an override.**  Asserted as the `use:` entry's own state (`ports` set, `overrides` empty), which is what keeps `construction-override-budget` out of it.
- **F17f — `as:` renames the generated set** (the A2-class hole).  The renamed ids appear in `alternate.generated` and the un-renamed ones do not, so §8.0's counting rule still charges the owner.
- **F17g — one device, twice, in one alternate.**  Works with `as:`; raises *"would overwrite"* without it.
- **F17i — the owner is untouched**: period's `dot.foot` still carries neither junction nor terminal after a consumer declares one.
- **F17k — a port's degree is monotone under instantiation**, over every `use:` in the shipped corpus.  This is the ruling that drops the symmetric `terminal:` form, asserted rather than argued.
- **`weld-not-incident`** — the corpus passes; pointing l's weld at a node its device does not meet fails.
- **Prose** — the device clause names the device, the weld, the renames and the port that becomes a joint.

### f19. `reaches:` and the `identity:` warrant

Falsifies: *"identity is checked by the structural suite"* — which was false for h in the only respect that matters.

- **F18a — h's warrant is an `identity:` citation and the `default` tag is gone.**  `lint`'s `default seeds` reads **9**, and the constant in `tests/test_lint.py::CENSUS` moves 10 → 9 with the reason beside it.
- **F18b — the reach claim can fail.**  A row naming `cap_height` where nothing comes near the cap line raises `identity-reach-unmet`.
- **F18c — the laundering door is shut.**  `{v: seed(...), identity: reaches}` raises `identity-warrant-over-a-magnitude`; a metric outside the declared reach raises `identity-not-in-the-reach`; carrying both a citation and a tag raises `identity-and-evidence`.  **This is the test the design rests on and it was written first.**
- **F18d — identity.yaml is still number-free.**  F13's sweep returns empty with `reaches:` present.
- **F18e — h and n are distinguishable in the structural layer**, in exactly one dimension; and so are l/plain and I/plain.
- **F18f — byte identity**: h's charstring is unchanged in all four genomes (2026-09-08: was five before `reference-fit`'s retirement).
- **F18g — prose round-trip**: *"and its stem.top runs to the ascender, which is what makes it this letter"*, with no number; TOTAL 0.

### f20. The fact3 range rule

Falsifies: *"a fact3 row's value is checked against its own measurement."*

*(**`fact3` is retired for `sample`, 2026-09-05.** The range rule itself is unchanged, so this section stands as written: read every `fact3` below as `sample`, and every `fact3-*` diagnostic id under its `sample-*` spelling. Two deltas the rename carries: the row now accounts for **`n`** sample members rather than three named references, and `fact3-readings-unseparated` is retired — an unattributed reading list is the norm, not a deficiency. The new load-time error `sample-names-a-face` has no F19 line here.)*

- **F19a — the vacuity is closed on the real rows.**  Substituting `max(readings) + 10` into a row's value raises a `fact3` value-range failure on **all 38** value-carrying rows — the message is *"must lie WITHIN the range its own READINGS"*. *(This line named a diagnostic id `fact3-value-outside-readings` that does not exist; the real ids are `fact3-readings-missing`, `-unknown-reference`, `-incomplete`, `-too-few`, `-mixed-shape`, `-unseparated`, `fact3-record-disagrees`, `fact3-degenerate-unexplained` and `fact3-spread-unexplained`. Corrected 2026-09-03; the count 38 is right and is asserted in `tests/test_springs_and_ports.py`.)* Under the old rule that substitution PASSED on eight of them.
- **F19b — `f_hook_ink_top` is the case the audit found.**  It is now `kind: control`, value 1.375, `aims_at: f_hook_ink_reach`, whose readings are [1.391, 1.404] — and 1.375 is outside them.  f.yaml cites it as `control(...)`, the form its kind requires.
- **F19c — the shape rules fire**: a transcription (`fact3-record- disagrees`); a missing `readings:`; a row that does not account for three references; a half-span row.
- **F19d — a degenerate range says why** (`fact3-degenerate-unexplained`).
- **F19e — the census moved exactly as predicted**: ledger rows 144 → 145, controls 27 → 28, fact3 42 unchanged, unmeasured 39 unchanged.
- **F19g — no reading was invented.**  Every reading in all 42 rows is a numeral already present in its own `record:` — one green line for the whole migration.
- **The unseparated rows are reported and named**, six of them, and every row spreading more than 2× tolerance carries its `spread:` note.

### f16. Envelope declarations (DESCRIPTION-SPEC)

Falsifies: *"the declaration is a cache of a measurement, not a second source of truth."*

- ~~Every declared `observed:` and `classes:` range **re-derives** from the bound verdicts artifact (12 observed style parameters, exact); a drifted range is an `envelope-range-drift` error, asserted by mutating one.~~ **Replaced.** The ranges were the cache; all 130 of them were exactly the bound row's own min/max, nothing but this check read them, and they were numbers inside the corpus tier. They are gone — `envelopes.carrier_ranges` reads the range off the row at the point of use, so the declaration *is* the row and `envelope-range-drift` cannot fire. What is asserted instead: every declaration **resolves** (13 observed style parameters, ranges compared against the row), and the failure mode the split into two files actually creates — a declaration whose style parameter the registry no longer declares — is an `envelope-unknown-carrier` error, asserted by adding one.
- The 21 declarations account for the study's 26 style parameters exactly: the five without a declaration site are named, each with the decision that removed it. *(The declarations changed file, not membership.)*
- F6's `unobserved-envelope` column is committed at **9** and every entry names the measurement that would close it. *(It reads **8** today — one was closed by measuring it. The column is a must-not-**grow** baseline, so a smaller number is the gate working. Note added 2026-09-03.)*
- The four `proxy:` bindings are marked, and none is its own parameter's `evidence:` warrant.
- `src/phene_type/resolver`, `src/phene_type/render` and `src/phene_type/build` import `schema.envelopes` **nowhere** — F8's grep half, made structural, so an envelope has no path into a rendering.

### f21. `transform_alternate`'s field completeness

Falsifies: *"a whole-glyph transform maps every statement the alternate it turns makes."*  It did not: six fields rode through `replace(...)` unmapped and one of them carried a sign.  Implemented in `tests/test_transform_alternate.py`; **19 of the 44 are red before the fix**, which is what separates a bug fix's tests from a design's.

- **F22e — `use:` maps through the transform.**  A consumer welded at a node whose name the transform renames resolves under `rotate180`, `mirror-h` and `mirror-v`.  The weld value and the `as:` image are BOTH required: map only one and the other's check fails.  `mirror-h` renames nothing here and is the control.
- **F22f — `as:` keys do not map and `as:` images do**, as a dict comparison.  A device is read, never edited (§5.2), so its own ids are not this transform's to move.
- **F22g — `turn-over-a-stack`.**  `i` under `mirror-v` or `rotate180` raises; under `mirror-h` the stack survives with its axis mapped and its two lengths untouched.  The refusal fires before the alternate is rewritten, so the message names the construct and not a generated node.
- **F22h — `camber:`'s sense, in ink.**  Six cases (three transforms × two chord orientations), each built BOTH ways: the derivation and a hand-authored twin with the endpoints reflected and the bow an author would declare. Rendered through `monoline.render` and compared contour point for contour point to 1e-9, plus an independent re-measurement of the drawn deviation in the probe's own units.  Also: the genome's delta turns with the neutral (asserted at +0.05), and `Bow.ratio` is never rewritten — the census and the §13.1 envelope gate read the authored magnitude.
- **F22m — `angle:`.**  `horizontal`/`vertical` are their own images under all five transforms; a numeric direction takes `(180 − θ) mod 180` under a single mirror and is unchanged under `rotate180`; a `tunable` angle is refused under a single mirror (`turn-over-a-tunable-angle`) and admitted under `rotate180`.  The premise — that the resolver reads an angle as a LINE and not a ray — is asserted rather than assumed.
- **F22n/F22o — `springs:`, `departs:`, `same:`'s anchor, and a landmark reference.**  The ids map; `by:` does not, because its rotation's sense comes from the member's own first interior constraint and turns with the glyph.
- **F22p — the completeness guard.**  `TRANSFORMED_FIELDS` must equal `dataclasses.fields()` for all 14 records the transform rebuilds; a field taking no map must carry six words saying why; and a rename-sentinel sweep fails if any source-side name survives anywhere in an image.  **Adding a field to `Edge` and not declaring its map is a failing test the same day.**
- **F22k — why it is byte-identical.**  The latency claim is a test: it walks every shipped `construction:`'s source alternate and fails the day one of these fields goes live, so the next change cannot inherit a byte-identity argument that has quietly expired.

### f-1c. `Tunable.reflected` — a settable coordinate under a reflection

`tests/test_reflected_dof.py`.  The gap `quoteright.yaml`'s header filed and LEDGER-OFFSETS §8 item 2 ruled closed: a `dof()` placement had no image under `mirror-h`, `mirror-v` or `rotate180`.

- **The algebra.**  `2c − v` lives in one function (`placement_constructs.reflected_value`); reflecting twice about one centre CANCELS (an involution, not a two-step fold that happens to agree); two different centres compose to a translation, computed exactly; the derived spelling `reflected(<value>, about: <c>)` wraps and unwraps exactly and is **refused at the corpus surface**, as `ledger()` is.
- **Both generators, both axes.**  A `construction:` records the frame's 0.5 on each axis it reflects and leaves the other axis's dial untouched (`mirror-h`, `mirror-v`, `rotate180`); a `symmetry:` records its own declared structural centre, over both the `generates:` path (z's shape) and the `mirrored` terminator (s's shape), and over a centre that is a frame limit rather than 0.5.  `ink(dof(x))` reflects through its wrapper with the domain intact.
- **The freedom is the same one.**  Feature, neutral, ledger row and evidence are asserted identical on both sides, so the image is not a second dial.
- **The delta is dialled BEFORE the reflection**, which is the whole point: one genome move takes both readings and they stay mirror images to the unit (`here + there == 2c`).  An unreflected dial resolves exactly as before, which is F7's warrant.
- **The prose says so** (*"at the mirror image, about the horizontal centre line, of …"*), and the `TRANSFORMED_FIELDS` census carries every field of the form.

### f22. `taper:` — the one width fact a description may state

Falsifies: *"a description states a stroke's PATH and the genome states its WIDTH, and the two are separable"* — half true, and the half that was false is the exclamation mark, drawn monoline with **+47.7 %** too much ink at its foot against a population of 72 faces in which sixty-eight narrow that bar and not one inverts it.  Implemented in `tests/test_transform_alternate.py`; every proof is a fixture, because **no shipped glyph adopts the construct**.
> **EIGHT SHIPPED GLYPHS ADOPT IT NOW (note added 2026-09-03).**
> `phene-type lint` reports `8 taper(s)`: `digits/one.yaml` and the seven
> punctuation files `parenleft`, `parenright`, `question`, `exclam`,
> `apostrophe`, `quoteleft`, `quoteright`. The fixture proofs below are
> unchanged and still run; the sentence about adoption was true at
> landing and is not now. This matters to a reader writing a new
> punctuation mark, for whom `taper:` is exactly the right construct.

- **F21a — the taper is what the declaration says.**  The rendered perpendicular ink thickness at the named end over the thickness at the far end equals the resolved ratio, in every genome, measured by root-finding on the rendered **contours** and not by reading the parsed field back.  The untapered control draws one width the whole way down.
- **F21b — the worked numbers are pinned.**  neutral-grotesque 88.00 / 53.36 at r = 0.6064; humanist 84.00 / 50.94. (2026-09-08: `reference-fit` retired by decision, BOUNDARIES §2 rule 7 §3.E; it read 88.00 / 53.36, same as neutral-grotesque.) A refactor that inverted the multiplier's sense or applied it in the frame instead of in arc length would move all four.  The ratio is genome-independent by construction, which is the property that makes it a description-layer statement.
- **F21c — `taper:` is not `camber:`.**  PROBE-BATCH §3.1's own discriminator, turned on the constructs: a declared taper moves the two ink edges in **opposite** senses and leaves the centreline where it was to a unit; a declared bow moves both in the **same** sense.  This is the test that proves the two are two constructs.
- **F21d — the tent peaks at the middle.**  `m(0) = m(1) = r` and `m(½) = 1` exactly, with the waist keeping the untapered law's own value. Not a convention: `parenleft_thickness_over_lc_stem` is 1.0017.
- **F21e — the gate is not weakened.**  `_check_body_box` still reads `glyph.law.weight(role, 90.0)` — the untapered full weight — asserted by **finding code**, because the first "optimisation" anyone will propose is to make the check taper-aware, and the `ratio ≤ 1` rule is what makes the untapered reading sound.
- **F21f — every refusal of §2.7.**  Parse: `taper-by-a-magnitude`, `taper-by-a-role-param`, `taper-three-nodes`.  Static: `taper-unknown-node`, `taper-not-my-node`, `taper-duplicate-node`, `taper-on-a-stack`, `taper-on-a-loop`, `taper-on-an-attach-host`, `taper-into-a-junction`.  Resolve: `taper-widens` as an **error** and `taper-inert` as a **warning that does not gate**; either way the stroke keeps the law's own width, so the diagnostic is the answer and never a wrong picture.
- **F21g — the id map.**  A fixture deriving from a tapering one by `rotate180` or `mirror-v` gets `at:` mapped to the opposite node; under `mirror-h` it is unchanged.  This is the test that would have caught the class of defect it fixed.
- **F21i — the census sees it.**  `phene-type lint` reports `0 taper(s)` at landing and `1` after a fixture adoption, read off the **authored** body, so a turned image beside its source is not counted twice. *(The landing reading; it reports **8** today — see the adoption note above. The property under test, that the census reads the authored body, is unchanged. Note added 2026-09-03.)*
- **F21j — prose round-trip.**  The rendered prose names the narrow end, the feature and the neutral; `describe.py --all --counts` stays TOTAL 0.

### f23. `about: {frame | extent}` — the turn's CENTRE

Falsifies: *"a whole-glyph 180° turn is a turn"* — it is a turn **about the frame**, and for a mark occupying a narrow band inside its frame that is the wrong centre by 525.5 font units.

- **F22a — the default is today.**  Every shipped `construction:` parses `about: frame`, `lint` reports `0 turn(s) in place`, and writing the default out explicitly changes no drawing.  This is the landing gate. *(**Two shipped glyphs now declare `about: extent`** — `punctuation/quoteleft.yaml` and `punctuation/quotedblleft.yaml` — so `lint` reports `2 turn(s) in place`, and §f23's own B2 hook fired correctly: the language-gaps record carries `B2 MEASURED: quoteleft` and `B2 MEASURED: quotedblleft`. The landing gate is kept as what was proved.)*
- **F22b — the centre is pinned numerically.**  On the quote fixture, `about: frame` puts the image's top at **228.0** and `about: extent` at **748.2** under neutral-grotesque, against a measured 753.5: residuals of 525.5 and 5.3 units, a factor of 99.
- **F22c — the image band equals the source band**, to 1e-9, on both axes and in every genome.  This is the review's obligation as an assertion rather than as an argument, and it is what makes `extent` structural.
- **F22d — the taper turns with the mark.**  Gap F and gap G's joint test: the turned mark's `taper:` names the same node, the ids do not move, and the rendered ink comes out thick at the bottom with nothing authored.
- **F22i — the refusals of §3.8**: `turn-about-unknown-word` (parse), `turn-about-a-reframe`, and `turn-about-a-degenerate-extent` at resolve.
- **F22j — the override channel is unweakened.**  A quote that declares `about: frame` and tries to override its way back raises `construction-override-budget` at 2 of 2 placements.  The construct is right partly *because* the alternative is refused by an existing gate, and that is asserted rather than assumed.
- **F22l — prose.**  `extent` reads *"turned about its own middle"*; `frame` says nothing new, which is what keeps every shipped file's prose identical.
- **G1 — a welded device turns with its consumer** (§9 item 1, decided at this ).  The image's device run is the source's run reflected about the frame, point for point, under all three reflecting transforms; the turn is recorded on the `DeviceUse` and composes as a symmetric difference; and a v-turned consumer welding `i/tittle` raises `turn-over-a-stack` at the instance.
- **B2 — the ink displacement is measured at adoption, not predicted.**  A standing hook: the day a shipped glyph declares **both** constructs the suite goes red until the language-gaps record carries a line beginning `B2 MEASURED: <glyph>`.  §4/B2 is a BLOCKER on adoption, and a blocker that lives only in prose is one the adopting change can read past.  Beside it, the quantity is shown to be real on a fixture — and **larger than B2 predicts**: 22.6 units measured against a predicted 20.3, because the half-widths project onto the reflected axis through the mark's own lean, and **exactly zero** for a `cut` terminal on a near-vertical stroke, whose cut plane passes through the node.  The prediction is a lower bound and depends on the terminal style, which is a third reason to measure it.

### The F-numbered gates, F1–F13 — where each one is defined and run

*(Index added 2026-09-03 by the documentation status sweep. These gates are cited by number throughout this document, throughout `docs/BOUNDARIES.md`, and by `phene-type --help` itself, and until now no normative document said where they were defined. Nothing here is a new rule: it is a table of pointers, and the definition sections are the arbiters.)*

**F1–F13 are the description language's own falsification gates**, and the table below is where each one runs. The §f sections of *this* document — §f0–§f5 and §f14–§f23 — are a different, older numbering, for the description-language falsification tests; the two do not correspond and never did.

| gate | what it falsifies | defined in | runs as |
|---|---|---|---|
| **F1** | the prose round-trip: every corpus file renders to prose and back | DESCRIPTION-SPEC §9 | `tools/describe.py --all --counts` (the render half; `parse_prose` has never existed: prose-authoring tooling is out of scope) |
| **F2** | derivation consistency: a solved DOF recomputes to 1e-6, and authoring a derivable value is an error | DESCRIPTION-SPEC §9 | `phene-type validate` |
| **F3** | transform integrity: perturb b's bowl and d/p/q follow exactly | DESCRIPTION-SPEC §9 | `tests/test_falsification.py`, `tests/test_constructs_on_letters.py` |
| **F4** | the coarse-vocabulary linter | DESCRIPTION-SPEC §9 | `phene-type lint`, gating inside `validate` |
| **F5** | the evidence audit: every citation re-resolved against the bound verdicts artifact, on all five dimensions | DESCRIPTION-SPEC §9 | `phene-type evidence`; `tests/test_evidence.py` |
| **F5′** | *(2026-09-08)* the bound verdicts artifact IS the probes': `verdicts.json` and `domains.json` regenerated whole from every probe's `official_run()`, in a fixed order, sorted by measure, and asserted equal to what is tracked row for row | DESCRIPTION-SPEC §9 | `python tools/regenerate_evidence.py --check`; `tests/test_evidence_runner.py` (skips with a fetch/drop-in message when the population's faces are absent) |
| **F6** | the essence census: marks, non-frame literals, seeds, tunables, unprobed, provisionals, `unobserved-envelope`, `beyond-observed` — a must-not-**grow** baseline | DESCRIPTION-SPEC §9 | `phene-type lint`; `tests/test_lint.py::CENSUS` |
| **F7** | behavioural non-regression: every glyph whose geometry moves is listed, with its score delta | DESCRIPTION-SPEC §9 | each round's own record; the OTF `cmp` in `tests/test_build.py` |
| **F8** | envelopes are descriptive, never prescriptive — the grep half plus the structural half | DESCRIPTION-SPEC §9 | `src/phene_type/schema/envelopes.py`; `tests/test_falsification.py` |
| **F9** | feature-keyed, never identity-keyed: no glyph name on a style path | DESCRIPTION-SPEC §9 | `tests/test_falsification.py`, `tests/test_neutrality.py` |
| **F10** | **no magnitudes**: a description carries no authored number. Two independent halves, a parser walk and a comment-stripped grep | DESCRIPTION-SPEC §9 | `phene-type ledger`, and inside `validate`; `src/phene_type/schema/magnitudes.py` |
| **F11** | **ledger integrity**: every reference resolves to exactly one row, every row has a consumer, every kind is checked by its own rule | DESCRIPTION-SPEC §9 | `phene-type ledger`; `src/phene_type/schema/ledger_check.py`; `tests/test_ledger.py` |
| **F12** | **stage isolation**: a renderer reads only presentation-stage parameters | DESCRIPTION-SPEC §9 | inside `validate`; `src/phene_type/schema/stages.py` |
| **F13** | **identity-layer purity**: `identity.yaml` contains no numbers | DESCRIPTION-SPEC §9 | inside `validate`; `src/phene_type/schema/purity.py` |

`phene-type validate` runs F2, F4, F6, F10, F11, F12 and F13 in one command; `phene-type lint`, `phene-type evidence` and `phene-type ledger` are the standalone reports for F4/F6, F5, and F10/F11.

## g. Specimen-sheet artifacts (human review layer)

Every `phene-type eval` run emits PNGs under `build/eval/<genome>/`; human review is required at each milestone sign-off:

1. `glyphset.png` — all built glyphs on a labeled grid with metrics lines (baseline, x-height, cap, asc/desc, overshoot bands).
2. `compare-<glyph>.png` — per glyph, ours beside every role of the fit set at matched x-height, plus overlay heatmap (ours-only ink red, best-reference-only blue, agreement black) with soft-IoU/HD95 printed.
3. `junctions.png` — close-up strip of every junction at 8× with the 1.5-stem density windows and ratios printed; ≥ 1.30 flags ringed.
4. `spacing.png` — the §c strings shaped, per-pair gap bars with deviation-vs-reference annotated; reference rendering below.
5. `waterfall.png` — pangram at 8, 10, 12, 14, 18, 24, 36, 72 px equivalent.
6. `texture.png` — a paragraph block in ours vs each reference at equal x-height and line length.
7. `skeleton.png` (monoline builds) — centerlines with nodes, junction kinds, counters and mouth chords labeled; the debugging view of the resolver and the substrate for f2's skeleton measurements.

### The round pins are snapshots, not gates (decision of 2026-09-14)

The round modules above -- `test_punctuation_composition.py`, `test_probe_claims.py`, `test_terminal_cut.py`, `test_exclamation_and_rail_fit.py`, `test_tail_departures.py`, `test_corner_orientation.py`, `test_five_shoulder_corner.py`, `test_aperture_terminal.py`, `test_question_tail.py`, the round-census half of `test_evidence_completion.py`, and the "this probe owns N ledger rows" census lines in `test_punctuation.py`, `test_dot_family.py`, `test_falsification.py`, `test_springs_and_ports.py` and `test_ledger.py` -- froze one round's exact published numbers: a position, an angle, a ratio, a row count, a census tally. Those assertions are now `snapshot("<name>", value)` calls (`tests/snapshot.py`), compared against `tests/fixtures/snapshots.json`.

**The rule: a moved snapshot is a diff to review, not a failure.** A drifted value emits a `UserWarning` naming the old and new readings and the test still passes; a key with no recorded value is recorded and warned about once. What stays a hard assertion is everything structural -- a row exists, a kind is one of a set, a value is inside a population band, a file parses, a diagnostic fires, a probe reproduces its own published table.

**The population bands remain the failing bar.** `tests/test_population_gates.py`, `tests/test_skeleton_eval.py` and the other band gates are untouched by this and fail as they always did; a lowered bar is reverted, not argued.

Refresh after reviewing a drift:

```
PHENE_UPDATE_SNAPSHOTS=1 .venv/bin/python -m pytest tests/<file>.py -q
```

then commit the `tests/fixtures/snapshots.json` diff with the change that moved it.

## h. Test inventory by kind (implementation map)

*(Rebuilt against the suite on 2026-09-03. It had seven rows against a 34-file, 1023-test suite, and two of the seven named files that were never written: `tests/test_determinism.py` and `tests/test_reconstruction.py`. Rows are added for every suite that gates something this document or the release gate names; the per-round records under `docs/research/` are the arbiters for the rounds' own fixtures.)*

| suite | lives in | runs | gates |
|---|---|---|---|
| unit: schema/validation | tests/test_schema.py, tests/test_construct_parse.py | every commit | DESCRIPTION-SPEC §10 incl. duplicate-key rejection, budget, aperture arity; the v2 construct grammar |
| unit: curves/resolver | tests/test_resolver.py | every commit | form constructor properties (G2, arch blend+through rule, spring via-frame, loop projection, aperture convergence + clamp warning) |
| unit: renderers | tests/test_render.py, tests/test_grotesque.py, tests/test_raster.py | every commit | §7's renderer contract, the two-sided construction, deterministic rasterization |
| **e: determinism** | **tests/test_build.py** (`test_shuffled_glyph_order_gives_an_identical_otf`, `SOURCE_DATE_EPOCH`) — *the planned `tests/test_determinism.py` was never written* | every commit + CI matrix | §e 1–4 |
| f0–f3, f5 | tests/test_falsification.py | every commit | as above |
| **f4 (formerly the single-face reconstruction exam)** | **§a/§b/§c above** — *2026-09-08: `tools/fit_reference.py` and the `reference-fit` genome it fitted were retired (decision of 2026-09-08); there is no longer a single-face special case, and the fit test scores every shipped genome against the replication subset instead* | milestone sign-off (slow) | §f4 |
| f14–f23 (the construct rounds) | tests/test_offset_and_along.py, test_springs_and_ports.py, test_transform_alternate.py | every commit | §f14–§f23 |
| the evidence and ledger gates | tests/test_evidence.py, tests/test_evidence_completion.py, tests/test_ledger.py | every commit | F5, F6's envelope column, F10, F11, and BOUNDARIES §3's comment rule |
| **the evidence runner** | **tests/test_evidence_runner.py** (`tools/regenerate_evidence.py --check`) | every commit where the population's faces are present; skipped, with what to fetch and drop in, where they are not | **F5′**: `verdicts.json` and `domains.json` are what the probes produce, row for row. It is minutes, not seconds — the slowest test in the suite — because it runs every probe over all 72 faces. It REPLACED the artifact-ORDER machinery: six modules used to assert each round's rows sat in one contiguous block in landing order, which was a proxy for "nothing was rewritten" that could not catch a rewritten row, a drifted method or an orphan. The probes' own `--check` guards (over the four-face replication set) are the cheap loop |
| the corpus rounds | tests/test_punctuation.py, tests/test_punctuation_composition.py, tests/test_dot_family.py, tests/test_probe_claims.py | every commit | the 79-glyph corpus's own claims, and batch 19's pre-registered probes |
| the render rounds | tests/test_tail_departures.py, test_renderer_quality.py, test_shape_quality.py, test_exclamation_and_rail_fit.py, test_question_tail.py, test_terminal_tangent.py, test_five_shoulder_corner.py, test_composition_claims.py | every commit | each round's measured claims, pinned so a later round cannot silently undo one |
| lint and census | tests/test_lint.py, tests/test_neutrality.py, tests/test_constructs_on_letters.py | every commit | F4, F6, F9, and each v2 construct exercised on a letter built for it.The migration's cohort replays are archived; the migration is complete, and F7 holds the same ground on the current tree |
| **the API and the third-party renderer** | **tests/test_api.py, tests/test_api_renderer.py** | every commit | `docs/API.md`'s contract (`__all__`, the docstring doctests, the version), and **half the release gate**: `test_api_renderer.py` extracts the renderer from `docs/RENDERERS.md` and compiles a font with it |
| **documentation status** | **tests/test_doc_status.py** | every commit | the reading path, the research index, and the drift classes the 2026-09-03 sweep fixed |
| spacing and kerning | tests/test_spacing.py, tests/test_kerning.py, tests/test_shape.py | every commit | §c, §d and §a's metrics as units |
| a–d quality | evaluate/ via `phene-type eval` | milestone sign-off + nightly | §a–§d at the milestone's tier |
| specimens | evaluate/specimen.py | every eval run | human sign-off |
