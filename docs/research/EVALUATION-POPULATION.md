# Evaluation against a population: what "the engine's quality bar" may mean

**Status: landed -- both tiers, the §c band, the gates re-cut (§4).** The rule it serves is BOUNDARIES §2 rule 6: evidence is population evidence, so success is judged against the whole curated population, never against hand-picked favourites, and any useful subset is chosen by a stated selection rule and addressed by role. This document says what the evaluation harness measures today, why that cannot answer the question the project asks, and the two-tier design that can.

## 0. The verdict, in one paragraph

The pipeline is corpus + genome → **resolver** → `ResolvedGlyph` (a typed skeleton) → **renderer** (a plugin) → contours → hygiene → spacing → OTF. The fundamentals are the description language and the resolver: they decide *where every structural point is*. The renderer decides *what ink to put around those points*, and ARCHITECTURE §7 makes it replaceable by design. Every quality gate the project has (TEST-PLAN §a soft-IoU, §c pair gaps) rasterises the **finished OTF** and overlaps it with a reference's ink -- the bottom of the pipeline, corpus, genome, resolver, renderer and spacing **folded into one number**. It cannot say which earned or lost the score, and no gate scores the skeleton at all (the skeleton renderer is exempt from IoU *because* a centreline cannot overlap ink). So the bar that exists measures the renderer plus the ledger's numbers, and its tolerance was set from two cross-design pairs drawn from three close cousins. The redesign is **two tiers, scored separately, both against the population**: tier 1 asks whether the *resolved skeleton* lands where a large population of real faces says characters are; tier 2 asks how a renderer/genome pair's *ink* sits inside that population's ink envelope -- reported per pair, never as "the engine's". Attribution then becomes routine: tier 1 holds and tier 2 drops, the renderer owns it; tier 1 moves, the language does.

## 1. What is measured today, and against what

| gate | measures | at stage | against | tolerance from |
|---|---|---|---|---|
| §a soft-IoU / HD95 | ink overlap per glyph | OTF, rasterised | best-matching of 3 faces | 2 cross-design pairs (TEST-PLAN §"Calibration pairs") |
| §b failures | per-glyph min IoU | OTF | same | same |
| §c pair gaps | ink-to-ink gap per pair | OTF, shaped | same | same |
| M1 skeleton proof | *exempt* | -- | -- | -- |
| validate / lint / evidence / ledger / hygiene | rules | corpus, ledger, contours | internal consistency | -- |

The structural gates are rule gates: number-freedom, provenance, closed contours. None asks whether the structure matches the world. The only attribution method in use is differential -- hold the corpus and resolver, swap the renderer, compare -- and it ends in one folded score.

What already exists to build on: 75 wide faces on disk under `refdata/wide/` (44 hash-verified in `MANIFEST.md`); `verdicts.json`, 582 population rows with n, mean, sd, range and a verdict each; `domains.json`, each measure's subject glyph and reference frame; `style-space.json`, a faces × properties matrix with its eigen-decomposition, i.e. an embedding of the population; `tools/measure_wide.py`'s `WideProfile`, the ink-geometry probes that produced all of it; `evaluate/shape.py` (`soft_iou`, `aligned_coverage`, `hausdorff`) and `evaluate/raster.py`; and `evaluate/calibration.py`, the pair-band code this design supersedes.

## 2. The design

### 2.1 The population, and subsets of it

The reference set is the wide corpus, curated as BOUNDARIES §2.6 says. Every number below is over it. Where a subset is wanted -- a fit target, a per-class band, a cheap proxy for a full-population score -- it is selected **algorithmically in the style-space embedding**: k-medoids over the face rows of `style-space.json`'s matrix, k stated, seed stated, and the chosen faces written to `refdata/wide/subsets.json` with the rule that chose them. A subset may land on any faces. `tools/select_subset.py` is the tool; nothing else picks faces.

> **Amended.** Four things in the
> paragraph above are now different, and each is a tightening rather than a
> change of design:
>
> 1. **The rule is a library function**, `phene_type.evaluate.subsets`, and
>    every consumer calls it at run time -- the probe guards' `--check`, the
>    §a/§b/§c fit test, and `tools/select_subset.py`'s CLI. The tool shows
>    and caches the answer; it is not where the answer lives.
> 2. **`subsets.json` is a cache, and it is gitignored.** It names the faces
>    the rule landed on, which is a per-face fact about the population, so
>    §3 keeps it out of version control on the same ground as the embedding
>    it is computed from. Nothing reads it as an authority and deleting it
>    changes no behaviour.
> 3. **There are two subsets, one rule, two scopes.** `span-8` (k = 8 over
>    the whole candidate list, unchanged) is the comparison set. `class-1`
>    (k = 1 inside each style class, four faces) is the **replication set**:
>    every probe tool's reproduction guard measures its published columns on
>    it, and TEST-PLAN §a/§b/§c score against it.
> 4. **The candidate list no longer excludes anything by name.** §4.2 below
>    records "the primary sample is excluded by §2.1", and that exclusion is
>    gone: the population's two proprietary drop-in faces are candidates on
>    the same terms as every fetched face (decision 1). 70 candidates → 72;
>    `span-8` chose the same eight. A missing font file is now an error
>    naming what to fetch, not a smaller candidate list -- because a subset
>    that depends on what is on this machine is not a stated rule.
>
> And the vocabulary: a subset's members are addressed by **role** --
> `grotesque-representative`, `fit-set-3` -- everywhere outside the
> population manifest and the rule's own output. Which face fills a role is
> the rule's answer and it is recorded there.

### 2.2 Tier 1 -- the skeleton against the population

**Question.** Does the resolver, given the corpus and a genome, place structural points where the population places them?

**Instrument.** For each wide measure whose domain (`domains.json`) is a quantity a `ResolvedGlyph` states -- a bar height over the frame, an arm's reach over the width, a junction's position, a bowl's extent -- an *adapter* computes the same ratio from the resolved skeleton, in the same frame. The measure's population row supplies mean, sd and range. The score per measure is the z-score against the population and, for BANDED rows, membership of the class band. The report is per glyph and per measure, and its headline is **the share of INVARIANT and BANDED measures the skeleton lands inside**, with the outliers named.

**Scope for the first landing.** Not every measure has a skeleton counterpart; ink-only quantities (stroke contrast, terminal shape) do not, and are tier 2's. Start with the measures the corpus already cites through `observed()` and every INVARIANT row whose domain is a frame ratio; grow the adapter table from there. The adapter table is data (measure → how to read it off a `ResolvedGlyph`), kept beside the code and gated: an adapter that names a measure with no verdict row is an error.

**Module.** `src/phene_type/evaluate/skeleton_eval.py`, exposing `evaluate(resolved: ResolveResult, wide: WideCorpus) -> SkeletonReport` and `markdown(report)`. Renderer-free by construction: it never sees a contour.

### 2.3 Tier 2 -- a renderer/genome pair against the population's ink

**Question.** How does this pair's ink sit inside the envelope of how real faces draw the same character?

**Instrument.** For each glyph, rasterise every face in the population (or a §2.1 subset) at matched x-height and aligned as §a aligns, and average the rasters into a **consensus map**: at each pixel, the fraction of faces with ink there. The map is the population's ink distribution for that glyph. Two scores per glyph, both reported: **soft-IoU against the map** (the map is a soft mask; `soft_iou` already takes one), and **envelope membership** -- the share of our ink that lies where at least a stated fraction of faces put ink, and the share of high-consensus ink we miss. Per-face IoU remains available as a *fit test* for a genome that declares a target face, and is reported as that.

**Tolerance.** The population's own disagreement replaces the two-pair band: the distribution of each face's soft-IoU against the consensus map built *without it* (leave-one-out). A pair that scores inside that distribution's central range draws like a member of the population. This is what the §"Calibration pairs" section of TEST-PLAN becomes.

**Module.** `src/phene_type/evaluate/envelope.py`, exposing `consensus_map(glyph, faces, x_height_px) -> Map`, `evaluate(result: BuildResult, faces, ...) -> EnvelopeReport`, and `markdown(report)`. `tools/measure_population_band.py` computes the leave-one-out disagreement distribution once and writes `refdata/wide/population-band.json` (aggregates only, per glyph: n, median, p05, p95 -- never a per-face row, BOUNDARIES §3).

### 2.4 Reporting

`api.evaluate` grows two sections and changes no existing one: `skeleton` (tier 1) and `envelope` (tier 2), each with its own markdown. *(As landed, 2026-09-05: tier 1 is its own public call, `api.evaluate_skeleton`, because it takes a `ResolveResult` and runs on a clean install; tier 2 is CLI-only beside §c/§d, because it needs the wide faces on disk -- §4.1, §4.2. `phene-type eval` writes both reports and prints each as its own line.)* The existing §a/§b/§c numbers stay, labelled for what they are -- a comparison against a small fit set -- until TEST-PLAN's gates are re-cut over the population, which is a later, recorded decision. **No score is ever printed as "the engine's"**: tier 1 is the resolver's, over the corpus and a genome; tier 2 is a renderer/genome pair's.

## 3. What this does not change

The corpus, the resolver, every renderer and every shipped build: this is measurement, not drawing, and the ten shipped builds stay byte-identical. The ledger is untouched. The primary sample keeps exactly one evaluation role -- a *fit target* for genomes derived from it -- and loses the other.

## 4. Landing record

Filled in by the landing: the adapter table's first contents and coverage (how many wide measures tier 1 reads), the subset rule and its chosen faces, the population band's per-glyph aggregates, the tier-1 and tier-2 numbers for each shipped renderer/genome pair, and which of them the two tiers attribute differently from the folded §a score.

### 4.1 Tier 1

`evaluate/skeleton_adapters.py` (the table and its reading vocabulary), `evaluate/skeleton_eval.py` (scoring and markdown), `tests/test_skeleton_eval.py` (33 tests); public as `api.evaluate_skeleton`.

**Coverage.** First pass, 59 of the 102 INVARIANT + BANDED rows adapted -- INVARIANT 19/26, BANDED 40/76, 7 "not yet". **Second pass, same day: 63 adapted, 39 out of scope, 0 not yet**; nothing unclassified, and a test keeps it so. Of the seven, three were adapted honestly -- `cross_n_u_skeleton_rms_over_lc_stem` (the population's scan probe reproduced on butt-capped stroke polygons; the terminal bias cancels, and the compiled fonts read the same 0.0000) and the two `cross_a_single_b_bowl_*_delta` rows (sub-population rows: the adapter applies the population's own storey test, so a double-storey genome reports "outside the row's population" rather than a number). Four were moved to out-of-scope with *measured* reasons: the two `*_mirror_mismatch` rows are an identity (a reflection in x preserves every scanline's run count -- asserted by a test); `s_skeleton_mirror_rms` reads 0.2407 on the skeleton against 0.1628 on the same genome's ink, a 0.078 gap against a 0.075-wide band; `comma_left_edge_second_riser` reports a butt seam the welded comma does not have. `a_spur_over_lc_stem` was found filed by its divisor rather than its quantity, and adapted. Out of scope, three families: stroke weight and contrast (19 rows), ink-region residuals and coverage ratios (7), and the ink footprint of a terminal -- serif head and foot spans, T's arm drop (8) -- plus `g_eye_ink_top_over_x_height`, which measures overshoot itself. Not yet (7): the four `space: centreline` rows, `comma_left_edge_second_riser`, and the two `cross_a_single_b_*` deltas, which need a's single-storey variant resolved beside the default.

**Headline, the five shipped genomes** (inside / read, second pass): humanist 46/61 (75.4 %), neutral-grotesque 53/61 (86.9 %), reference-fit 53/61 (86.9 %), test-binocular 54/61 (88.5 %), test-single-story 51/61 (83.6 %). One new finding from the second pass: humanist's `cross_n_u` reads 0.0000 against a humanist band of [0.0028, 0.2595] -- our n and u are exactly congruent where no humanist face in the population is.

**Outliers common to all five**, each checked against the compiled font and real: `B_upper_foot_over_height` and `B_eye_counter_bottom_over_cap` (0.600-0.607 against a population 0.545-0.597, z ≈ +2.7…+3.4 -- B's eye floor sits ~4 % of cap too high), `question_over_period_dot_height_ratio` (1.088 against a mean of 0.988 -- our question's dot is ~9 % taller than our period's where the population makes them equal), the `c`/`C` apertures (~30 % under band), `R_bowl_widest_at`, `A_foot_gap_over_width`. Grotesque only: `g_loop_left_over_width` (the single-storey g's loop does not reach ink-left; test-binocular's does). Humanist only: `colon_upper_over_lower_dot_height_ratio` 1.133 against 0.965-1.009, and five R/o/P/l rows marginally outside. **These are the first findings tier 1 exists to produce: language- and corpus-level, attributable to no renderer.** Each is a candidate description or ledger change with its own disposition; none is touched here. *(Added by the ledger migration, Two more description-level changes are open by decision -- s's upper terminal construction, whose face cannot yet sit at the population's 0.837 without leaving the body box, and t's crossbar placement, which is drawn around a stem the population puts 6 % of the width further left.)*

*(Added 2026-09-05 from an inspection of the serif builds -- four findings, triaged by where the decision is made rather than where the symptom shows:)*

* **The cut plane at a corner -- language-level, the important one.** K's arm (`{h: inboard(right), v: top}`), k's leg (`{h: right, v: bottom}`) and x's four terminals each sit on *two* frame limits, and ARCHITECTURE §5.2's tie-break resolves the cut plane vertical, so the serif device -- which places a serif on the terminal's own resolved plane and never decides orientation itself -- draws a vertical serif where every serif face draws a horizontal head or foot. The serif population is the evidence; the device's own rule 1 (a diagonal on the baseline resolves horizontal) already assumes the rule this contradicts. It is the language's because the same tie-break shapes the **grotesque** cut faces on those glyphs: fixing it is a description change with an F7 signature that moves shipped builds, beside the s-terminal and t-crossbar work.
* **G -- corpus, a class-selected variant.** Ours is the grotesque construction (bowl terminal at mid-height, bar turning in), so the device serifs the terminal it finds, mid-stem. A serif G is a different construction -- a vertical stem from the bowl to the bar, serifed at the top -- and the language's form for that is a `variant:` selected by class, as a's storeys are.
* **1 and 4 -- renderer, with possibly one corpus line.** The device reads `taper:` but a free end still takes a serif before the terminal's style is consulted; the 1's tapering flag should be skipped, and the 4's apex declares no terminal style yet, so `pointed` may need declaring before the device has anything to honour. Serif-renderer work.
* **The probe that would have caught the first of these.** Tier 1 cannot see cut-plane orientation: it is not a measured quantity in the wide corpus. **Add a probe** -- the orientation of the serif (or cut face) at each diagonal terminal that reaches a corner, over the serif faces of the population, as a per-role BANDED/INVARIANT row (arm-at-cap, leg-at-baseline, x's four) -- so that the tie-break rule is checked by measurement, and the next such rule fails a gate rather than waiting for an eye. *(Landed: §4.4 below.)*

**Decisions the design left open.** (1) A Python table rather than YAML: the binding is data (a frozen `Adapter` naming measure, subject, glyphs and its approximation in words) but the reading is geometry, and a YAML form would need a shape DSL -- more machinery than 59 rows earn. (2) The one approximation of ink from a skeleton is a *nominal pen*, stated once: an ellipse `stem_width × contrast`, scaled by the segment's resolved weight, swept along the centreline with butt caps; validated against the compiled grotesque (counter edges agree to ≤ 1 unit in x, punctuation box ratios to 0.3 %). (3) A rail point no further from another stroke's centreline than the wider half-width is inside that stroke, not on the counter boundary -- without this every bowl counter reads half a stem too wide. (4) **No overshoot**, the declared bias: ARCHITECTURE §7.3 makes overshoot the renderer's, so counter ceilings read ~`frame.overshoot` low; it is named on every adapter it touches and is why `g_eye_counter_top` misses by 0.02. (5) "Inside" is the observed range -- the whole corpus for INVARIANT, the genome's class row for BANDED -- not a multiple of sd, because several rows have sd 0; z is withheld below sd 1e-5. (6) `style_class` is an argument: a `ResolvedGlyph` carries no class, so the caller supplies the genome's.

### 4.2 Tier 2

`evaluate/envelope.py`, `tools/select_subset.py`, `tools/measure_population_band.py`, `refdata/wide/subsets.json`, `refdata/wide/population-band.json`, `tests/test_envelope.py` (24 tests).

**The subset rule.** k-medoids (PAM) on Euclidean distance over the face rows of `style-space.json`'s `scores` block -- each face's coordinates on the 8 retained rotated factors, which is the matrix's row space in the only form the artifact carries and the right one: the raw 262 columns are correlated probes of a handful of dimensions. **k = 8** because Horn's parallel analysis retains 8 factors (eigenvalue 8 at 6.809 against a null of 6.645; eigenvalue 9 at 6.385 against 6.461): one medoid per direction the population demonstrably has. Candidates are the 70 scored faces with a font file; the primary sample is excluded by §2.1. `span-8`, seed 0: eight faces -- 4 serif, 2 geometric, 1 grotesque, 1 humanist against a population 36/70 serif; which eight is what `tools/select_subset.py` writes to the gitignored `refdata/wide/subsets.json`, and `refdata/fonts.yaml` is where a member is named. Identical at seeds 0/1/2/7/99: no ties at this k, so the seed is recorded rather than load-bearing. That the grotesque chosen is the fetched copy of a family the drop-in group also holds is the rule landing on it, which §2.1 allows; nothing weighted it.

**The band** (75 faces × 100 glyphs, 256 px, leave-one-out by one stack sum per glyph): median-of-medians 0.3932, medians from 0.1783 (`_`) to 0.7442 (`.`); median p05 / p95 0.2374 / 0.4534. Faces disagree most on `_ ^ J = >`. Over the 78 letters, figures and punctuation it covered before the 22 symbols entered (2026-12-08) it read 0.4018, from 0.1907 (`J`), p05 / p95 0.2568 / 0.4606, and those 78 rows did not move. Aggregates only; a test asserts no face is named in the file.

**Tier 2 for neutral-grotesque / grotesque** (75 faces, 78 glyphs): median soft-IoU 0.4513 (min 0.2392 `J`, max 0.7358 `o`); median inside-envelope 75.1 %; median missed-consensus 1.8 %. Against the band: **51/78 in band, 0 below p05, 27 above p95** -- the 27 mostly capitals and figures.

**Decisions the design left open.** (1) Above p95 is not a defect: the map is the population's mean, so a centred face beats its own members; the report splits `glyphs_above_band` from `glyphs_below_band` and only the latter is a fault. (2) `missed` is consensus-weighted, `inside` is our-ink-weighted. (3) 256 px rather than §0's 512, cost being per face; measured first: over `a o m O s` the band median moves 0.002-0.003 against a band 0.20-0.32 wide. (4) The envelope population is the 75 files on disk, not the 70 with style-space rows -- style-space dropped five display/condensed faces for factor analysis, which is no reason to drop them from an ink envelope; the *subset* tool needs the embedding and so chooses among the 70. (5) Per-face IoU exists only behind `fit_target=`, labelled a fit test in the key, the field and the heading. (6) `subsets.json` is merged, never overwritten; `select_subset.py --check` reproduces every shipped entry.

**Wiring.** Tier 2 needs the wide faces on disk, so it sits where §c and §d sit -- `phene-type eval`, not the public API (API.md §2) -- and `population-band.json` is not installed, for the same reason `verdicts.json` is.

### 4.3 §c spacing against the population

`tools/measure_population_pairgaps.py`, `refdata/wide/population-pairgaps.json` (aggregates only), `spacing_eval.evaluate(..., population=)`, `tests/test_spacing_population.py` (22 tests). The follow-on §2.3 promised: §c's tolerance came from the three-face fit set, so its evidence base is now the population, measured by §c's own gap definition on every wide face shaped as §c shapes.

**The band** (75 faces kern-off; the 70 whose `kern` feature actually moves one of §c's pairs, kerned -- decided by shaping, not by reading GPOS, so the other five cannot make the kerned band a copy of kern-off): 104 pairs per mode; median of pair medians 0.2490 / 0.2415, median band width (p95 − p05) 0.1655 / 0.1561. The population disagrees most on `T|y`, `T|r`, `A|W`, `W|A`, `T|o` kern-off and `T|y`, `T|r`, `L|V`, `r|,`, `T|o` kerned -- cap/lowercase diagonals and the comma, exactly the pairs kerning is an opinion about. The kerned `f|t` band runs negative (real faces kern `ft` until the arm overhangs), so the artifact's test asserts ordering, not non-negativity. `n` is per pair per mode, so a thin band (`f|i`, `i|v` at n = 13, most faces ligating `fi`) is visible rather than hidden; a pair fewer than three faces set gets no band at all.

**neutral-grotesque / grotesque against it**: kern-off 67/70 in band, 3 below, 0 above; kerned 100/104, 3 below, 1 above. The three below are the same pairs both ways -- `o|f`, `r|t`, `r|d` -- set tighter than any of 75 real faces, and `A|T` kerned is looser than any. That is a finding the fit set could not have produced: an `r` right-sidebearing question, not a renderer's. §c's existing gates are unmoved and pass.

**Decisions the brief left open.** Both sides are findings here, unlike tier 2 where only "below" is: a gap looser than every face is as much a defect as one tighter. `population=` absent leaves every existing output byte-identical. `min_faces = 3` on write *and* read, so a hand-edited artifact cannot smuggle a two-face "population" into a report.

### 4.4 The corner-orientation probe

> **Note.**
> These 24 rows are the evidence the corpus now cites when it STATES the plane
> at those 24 terminals rather than leaving it to ARCHITECTURE §5.2's chain.
> The condition for it is exactly this section's unanimity: an
> authored `finish: {plane: ...}` is a claim that the plane is structure, and
> is written only where the population says so -- these 24 and nowhere else in
> the corpus. The probe is unchanged, its `--check` output is unchanged, and
> all 36 `ours/*` readings are unchanged: F7 was empty over all twelve builds,
> so there is nothing here to move. This section is therefore
> also the gate on the authored plane: a reading that stopped being unanimous would be the
> ground for taking an authored plane back out.

**What.** `tools/measure_corner_orientation.py`, batch `corner-orientation`, `refdata/wide/corner-orientation.json`; **24 rows** `<glyph>_<terminal>_cut_plane_deg` landed additively (verdicts 617 -> 641, domains +24, every pre-existing row byte-identical); `tests/test_corner_orientation.py` (8 tests) and the four sequence assertions extended. The probe the §4.1 finding called for, queued 2026-09-05, with one deliberate widening: the finding named K's arm, k's leg and x's four, and the rule under test (ARCHITECTURE §5.2, a node on **two** frame limits falling through to the perpendicular tie-break) shapes every diagonal terminal the corpus authors on a corner, so all of them are rows -- K's and k's arm and leg, x's and X's four, v's, V's, w's, W's, y's and Y's tops. A row over the 34 serif faces alone would have fallen under the family bar (`analyze_wide.MIN_N_FRAC`); every row is over the whole population with the class split the artifact always carries, and the sans half is evidence in its own right because the same tie-break shapes the grotesque cut faces.

**The quantity.** The orientation of the terminal's *face*: the outline beyond the point where the stroke's two edges stop being straight (fitted over a band clear of the knee, cross, vertex, crotch and bracket; departure at 0.10 of the run width, bisected), each piece weighted by its length times how squarely its outward normal faces the stroke's end. A slab's top, a cut face and a slab's far end count; the stroke's own edges are parallel to the direction and weigh nothing; a bracket faces back down the stroke and weighs nothing. 0° is a horizontal face (a head, a foot, a flat cut on the metric line), 90° a vertical face on the body edge, 90° minus the stroke angle a cut square to the stroke -- the ink's own reading of the plane `resolver/resolve.py:_cut_reference` chooses and the plane the serif device lays its slab along. The chord between the two departure points was the first candidate and is kept as a diagnostic: it reads the same plane on a cut and tilts with the brackets' asymmetry on a serif (a slab that sits flat on the cap line read 25° by chord), which is why it is not the row. A face under 0.25 stroke widths is a point, not a plane -- a pointed terminal, or the sliver a vertical plane makes of a shallow arm -- and states nothing. `METHOD` was fixed before the run; `--check` reproduces 192 published readings on a replication set of the three primary references, one serif face per subclass (the serif renderer's own choice: a guard made of sans faces alone would pass with the serif region deleted) and our two builds.

**The population's answer is unanimous.** At every one of the 24 corners, every face that reads at all draws a horizontal face: **1,716 readings, none vertical, none perpendicular, none oblique, none pointed.** Row means sit between 0.29° and 1.53°; the serif class's means between 0.31° and 2.47°; the largest single reading at any corner is 20.3° (a curved foot on k's leg), the next 14.8°, and 23 of the 24 rows top out under 12.2°. The non-72 n's are guard skips on single faces (ten faces whose k arm is not separable in the band, one K, one k leg), not a chosen population; no row is SUBSET-POPULATION.

**The verdict column says FREE on all 24, and that is the artifact's near-zero rule, not a disagreement.** `analyze_wide` caps its tolerance at a quarter of the row's mean so that a spread small in absolute terms must also be small relative to the quantity; for a mean under 2° that cap is the 0.3° floor, and a 4° range fails it. The claim the corner rule is checked against is therefore the row's `max` (and the census in the JSON), which `test_corner_orientation.py` asserts directly: under 22.5° on every row, in every class. The verdict machinery is not touched for one reading; the mismatch between a CV rule and an angle measured from a cardinal direction is noted here and nowhere else.

**Where our builds sit -- the gate.** The shipped grotesque (`neutral-grotesque`, seed 7) resolves 23 of the 24 corners horizontal and reads them at 0.00-0.01°; **K's arm resolves vertical and reads 89.87°** -- the sliver ARCHITECTURE §5.2 records as an open item, against a population maximum of 7.2° at that corner. The draft serif genome (`serif-transitional`) resolves **seven** corners vertical -- K's arm, k's arm and x's four -- and the device's vertical slab on each is tall enough to enter the stroke band, so the probe skips them as unreadable (recorded as `None` in the pre-registration, which is the defect stated as a non-reading). The two genomes differ only in weight; the plane at a corner flips with it, because the fit condition that declines the metric-line plane is tested at the ink's reach. No face in the population does that.

**What follows, unbuilt** *(built the next day -- K in all ten shipped builds and R in eight, every population gate unchanged, the acceptance test below flipped as written)*. The corner rule -- *the metric line supplies the plane at a corner* -- was written, measured and reverted twice (`_cut_reference`'s docstring; RENDER-FEEDBACK's R row) because it moved R's leg inboard on a glyph already 13 % too narrow. The population now says the rule was right about the plane at 24 of 24 corners; R's width is still the blocker. What lands it is a description change with an F7 signature (it moves K in every shipped build and x, k in the serif drafts), beside the s-terminal and t-crossbar work; its acceptance test already exists -- `test_co_our_K_arm_resolves_vertical_and_reads_vertical` pins today's 89.87° and is written to be flipped, with the value kept beside it. Also found on the way: `tools/measure_shape_quality.py` still built our own font from the pre-layout genome path (`src/phene_type/genomes/`), so every probe's `--check` that builds ours would have failed on a clean tree; fixed to `genomes/shipped/`.

### 4.5 The class reading of tier 2 -- report-only

**The question, raised 2026-09-07.** Should tier 2's consensus map be read **per class** when the quantity a glyph follows is FREE -- a family's to choose -- rather than a universal? The case that raised it: the humanist build's J now states the humanist class's own mean hook depth (`J_depth_over_cap`, FREE, eta-squared 0.30), is inside the population band, and yet its `missed consensus` against the 75-face map went 0 % -> 100 %. Either the map should be class-conditioned for such rows, or the humanist class's own n 13 / sd 0.121 is too loose to state a family on. Both are population questions, so both are answered here by measurement.

**What the four numbers compare against, from the code** (`evaluate/envelope.py`):

| number | our side | their side | who gates it |
|---|---|---|---|
| `soft_iou` | our ink, rasterised at matched x-height, ink-left at column 0, baselines shared | the **consensus map**: the per-pixel fraction of the 75 wide faces that ink there | nobody directly; it is what the band is read against |
| `inside_envelope` | weighted by **our** ink | the share of it landing where >= `DEFAULT_ENVELOPE_FRACTION` (0.5) of faces ink | **yes** -- the ratchet's second tier-2 assertion is that its median may not fall |
| `missed_consensus` | weighted by the **consensus value** | the share of the >= 0.75-consensus core we do not cover | nobody -- reported, never gated |
| `in_band` / p05-p95 | our `soft_iou` | the population's **leave-one-out** distribution: each face against the map built without it (`population-band.json`) | **yes** -- glyphs below p05 must be 0; above p95 is never a failure |

`tools/record_population_gates.py` records exactly `median_inside_envelope`, `glyphs_below_band` and the named below-band glyphs, plus the counts the run was over. Nothing else in the report is a bar.

**The J-hook finding reproduced** (75 faces, 256 px, grotesque renderer, seed 7): `neutral-grotesque` J soft IoU **0.2400**, inside **18.37 %**, missed **0.0 %**, in band [0.1211, 0.2442]; `reference-fit` **0.2505** / 18.23 % / 0.0 %, above p95; `humanist` **0.1267** / **1.46 %** / **100.0 %**, still inside the band. Identical to §6 of that record, to the digit.

**The design.** A second reading, computed over the faces of the genome's own declared `class:` alone -- its own consensus map, its own envelope membership, its own leave-one-out band -- and reported **beside** the population's, never in place of it. Three rules, and they are the whole of it:

1. **The population reading is never replaced or altered.** Every existing key keeps its existing value; the class reading is an added `class` block per glyph and `class_*` keys in the summary. BOUNDARIES §2 rule 6 makes the population the bar, and a family must not be able to widen its own exam by declaring a class.
2. **It is reported for every glyph, not for a chosen few.** The rejected alternative was to condition on tier 1's own vocabulary -- class-read the glyphs whose rows are FREE or BANDED, population-read the INVARIANT ones. It does not survive contact with the instrument: tier 2 scores *ink*, which folds every quantity a character states at once, so there is no honest per-glyph mapping from "this row is FREE" to "this glyph's ink is a family choice". A reading offered on some glyphs and withheld on others would be a hand-picked subset in all but name, which is the thing rule 6 forbids.
3. **A glyph is a finding only when it misses BOTH.** Below the population's p05 *and* below its class's p05 is `below-both`. Below the population's while inside its class's is `class-explained` -- a family choice, recorded, not a defect. The ratchet reads neither.

**The class band.** `tools/measure_population_band.py --by-class` -> `refdata/wide/population-band-classes.json`, the same leave-one-out method run inside each class of `faces.json`'s own **two axes**, aggregates only, and **`population-band.json` is left byte-identical**. The four classes present as files: serif 36, grotesque 16, humanist 13, geometric 10 (75 in all).

> **Re-keyed.** The class
> column is gone: a face carries `serif:` and `style:` and the class is
> derived (`envelope.face_classes` -> `model.description.class_of`). The four
> class keys below are now spelled `serif`, `sans/grotesque`,
> `sans/humanist`, `sans/geometric`, and `population-band-classes.json` is
> keyed by them. **No face moved class and no number in this section moved**:
> the counts, the medians, the widths and the `thin` marks are the same
> readings under the new keys.

Median-of-medians **0.4921 serif, 0.6084 grotesque, 0.6026 humanist, 0.5366 geometric** against the whole population's **0.4018** -- a face agrees with its own class markedly more than with the grand mean. The band is not *narrower* for it: median width (p95 - p05) 0.171 geometric, 0.196 humanist, 0.206 serif, 0.247 grotesque, against the population's 0.204. It is **higher** -- median p05 0.348 to 0.444 by class against the population's 0.2568. That is the whole mechanism of what follows: reading per class raises the target rather than loosening the tolerance, so it is a *harder* exam, not a softer one.

**The `min_faces` discipline, extended.** The existing floor (3 faces, on write and on read) is kept per class per glyph. A second, measured marker is added: a class under **21 faces** is `thin`, because with linear-interpolated percentiles over n samples p05 falls below the second-smallest whenever `0.05 * (n - 1) < 1`, i.e. n < 21 -- its p05 is an extrapolation past the extreme face rather than a place five per cent of the class reached. Three of the four classes are thin (geometric 10, humanist 13, grotesque 16); only serif is not. The artifact says so per class, the report says so per glyph and in its summary, and the markdown page says it in bold.

**The numbers, five shipped genomes, grotesque renderer, seed 7, 78 glyphs.** Population reading first, class reading second; every population column is identical to the recorded one.

| genome | class (n) | pop median soft IoU | pop inside | pop missed | pop in/below/above | class median soft IoU | class inside | class missed | class in/below/above | below-both | class-explained |
|---|---|--:|--:|--:|---|--:|--:|--:|---|--:|--:|
| `humanist` | humanist (13, thin) | 0.4279 | 72.7 % | 9.4 % | 69 / **0** / 9 | 0.5507 | 75.6 % | 9.4 % | 56 / **16** / 6 | **0** | **0** |
| `neutral-grotesque` | grotesque (16, thin) | 0.4513 | 75.1 % | 1.8 % | 51 / **0** / 27 | 0.6210 | 82.1 % | 2.5 % | 59 / **0** / 19 | **0** | **0** |
| `reference-fit` | grotesque (16, thin) | 0.4460 | 75.0 % | 1.1 % | 48 / **0** / 30 | 0.5998 | 78.7 % | 3.4 % | 64 / **1** / 13 | **0** | **0** |
| `test-binocular` | grotesque (16, thin) | 0.4475 | 75.1 % | 1.8 % | 51 / **0** / 27 | 0.6210 | 82.1 % | 2.5 % | 60 / **0** / 18 | **0** | **0** |
| `test-single-story` | grotesque (16, thin) | 0.4475 | 75.1 % | 1.8 % | 51 / **0** / 27 | 0.6165 | 82.1 % | 2.5 % | 58 / **1** / 19 | **0** | **0** |

**Which glyphs flip, and why.** No glyph anywhere is below the population's p05, so nothing can be `class-explained` and nothing can be `below-both`: **the rule changes no status in any shipped build today.** What moves is the other direction. `above p95 -> in band` is the commonest flip (23-28 glyphs in the grotesque families: `A B E F G H L N O P Q R U V W X` and the figures) -- the class map is a sharper target than the four-class average, so a build that beat the population's mean no longer beats its own class's. The reverse flip, `in band -> above p95`, lands on the glyphs whose ink is nearly a bare stem (`I l i one period`, plus `m n x y`), where every face of one class agrees and the map is almost binary. And 18 glyphs across the five builds go `in band -> **below** the class band`: `humanist` 16 (`B J K P S X Y c e f g k period s x z`), `reference-fit` 1 (`B`), `test-single-story` 1 (`a`). Those are new findings the population reading could not state -- and they are findings *against* the families, not excuses for them.

**The answer to the question, in one line: the class reading does not excuse the humanist J -- it convicts it.**

| reading | J soft IoU | inside | missed | band (p05-p95) | verdict |
|---|--:|--:|--:|---|---|
| `humanist` vs the 75-face map | 0.1267 | 1.5 % | **100.0 %** | 0.1211-0.2442 | in band |
| `humanist` vs the 13-face humanist map | **0.0571** | **0.4 %** | **100.0 %** | 0.0874-0.3390 | **below p05** |
| `neutral-grotesque` vs the 75-face map | 0.2400 | 18.4 % | 0.0 % | 0.1211-0.2442 | in band |
| `neutral-grotesque` vs the 16-face grotesque map | 0.4104 | 68.5 % | 0.0 % | 0.1534-0.3804 | above p95 |

Reading J per class does not rescue the 100 %: our humanist J covers none of the ink even three quarters of the **humanist** faces agree on, and against its own class it drops out of the band it was inside. Two measured caveats belong beside that number. First, the population's 75 %-consensus core for J is **131 px** of a 312 x 613 canvas -- 0.07 % of it -- because J is the letter the population disagrees about most (band median 0.1907, the corpus minimum), so "missed 100 %" over the whole population is one small blob just above the baseline at the stem's foot; the humanist class's core is **1500 px** and the grotesque class's **3893 px**, and the humanist build misses all of the first of those too, which is the stronger statement. Second, tier 1 says the skeleton is fine: `J_tail_left_reach_over_width` reads 0.7923 inside the humanist class band [0.5128, 0.8058] (z +1.27), and the hook depth is a FREE row, which tier 1 does not read at all. So the class reading has produced exactly the thing the two tiers exist to produce: a finding tier 1 cannot see and the population map hid.

**The decision.** Land the class reading **report-only**, in `envelope.py`, the CLI's `envelope.json` / `envelope.md`, and its own band artifact. **The ratchet keeps the population map** and gains no column: the J-hook finding's first horn is refuted -- the humanist number was not an artifact of an unconditioned map -- so there is no case for moving a bar on this evidence, and the second horn (13 faces is thin) is now a measured property carried on every class row rather than a suspicion. Report-only is also what rule 6 asks: the population is the evidence, and a class band is a subset of it whose selection rule (the corpus's own class column) is stated but whose n is small.

**What is report-only, and what recording it would take.** Report-only: everything in this section. To make the class reading a gate, four things would have to happen, and each is its own decision: (1) a signed-off ruling that a per-class bar is legitimate under rule 6 -- §2.1 does allow a subset chosen by a stated rule, and "the class the genome declares" is one; (2) the thin-n problem answered, because 3 of the 4 classes cannot witness their own p05, and a bar over 10 geometric faces is a bar over their extremes; (3) a genome per class, since geometric has none and the class column would never be exercised there (the J-hook record's standing gap); (4) `record_population_gates.py` taught to measure and record a `class` block -- `below-both = 0` as the absolute and the class median inside-envelope as a second ratchet -- which rewrites `tests/fixtures/population-gates.json` and is a recorded ratchet move in its own right. Today's tree would pass such a gate on `below-both` (0/78 in all five) and would have to *record* 16 below-class glyphs for `humanist`, which is the honest reason not to do it in the same change as the measurement.

**Open items.**

1. **`humanist`'s 16 glyphs below their own class band** (`B J K P S X Y c e f g k period s x z`). Nothing is gated by it. It is the first evidence that the humanist family is less a member of the humanist class than the grotesque families are of theirs -- and the humanist genome is also the one with the lowest tier-1 headline (75.8 %) and most outliers (16). The two sets were compared: tier 1's 16 outliers sit on 12 glyphs (`A B C P R c colon g l n o question`), and only **four** are also below the class band (`B P c g`). Twelve of the sixteen tier-2 class misses have no tier-1 outlier at all, which is the attribution the two tiers exist to make: the skeleton lands where the population puts it and the *ink* does not land where its class's ink is.
2. **The humanist J stays open, with its question changed.** It is no longer "should the map be class-conditioned" (measured: it makes no difference to the 100 %) but "why does our humanist J's ink miss its own class's core while its tier-1 reach row sits inside the class band" -- a renderer or hook-geometry question, not a scoring one.
3. **The grain.** `faces.json` also carries a `subclass` (neo-grotesque, old-style, transitional, didone, slab, gothic, legibility, humanist, geometric). Every subclass is thinner than its class, several far under the 3-face floor, so subclass bands are not measurable on this population; a wider corpus would make the question live.
4. **Geometric has no shipped genome**, so its band is measured and unread.
5. **The class reading costs a second consensus map per glyph** (about +25 % on a `phene-type eval` run over the population; the maps are cached within a run but not across runs). It is bought with a rasterisation the run has already paid for: both maps live in one stack of the same 75 rasters -- sum the class's rows and the rest separately and each map is one division away, which is the trick `measure_population_band.py` already uses for the leave-one-out band. Not done here, because the readable form was worth more than 25 % of one command's time until somebody measures that it hurts.
