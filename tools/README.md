# `tools/` — the index

Measurement probes, gates and instruments. Everything here runs from the repository root; `tools/probe.py` puts `tools/`, the root and `src/` on the path when it is imported, so a probe needs no `PYTHONPATH` and no `sys.path` preamble of its own:

```
python tools/<tool>.py [--check]
```

A tool lives here if the runner, a gate, the CLI, a test or a documented workflow invokes it. One-shot migrations and scripts nothing reads do not.

## Re-recording after a shape change: `rerecord.py`

THE way to re-record. After a change that moves an outline on purpose, one command rewrites every tracked file a tool owns, in this order, and shows what moved:

```
python tools/rerecord.py                  # the moved glyphs reported against HEAD
python tools/rerecord.py --before REF     # against another commit
python tools/rerecord.py --no-images      # records and the diff only
```

1. the generated genomes (`generate_genomes.py --write`);
2. the build digests, `tests/fixtures/build-digests.json`, from `f7_report.py --drafts` on this tree, while the same builds are taken on the `--before` tree (its tracked files exported with `git archive`, the current `f7_report.py` run on that tree's own sources and genomes) in a second process;
3. the README's figures (`readme_figures.py`) and 4. its numbers table (`readme_numbers.py`);
5. the population gates (`record_population_gates.py`): `--check` first, and the record is written only when it moved and no recorded bar would be lowered; without the reference fonts tier 2 is skipped, saying so, and tier 1 is still recorded;
6. the table in `docs/STATUS.md` (`status_table.py`);
7. `f7_report.py --diff` of the two sides: which charstrings moved, per build;
8. the specimen sheets of every shipped build into `build/signoff/` and, per build whose outlines moved, one image of only the moved glyphs (before, after, and the two overlaid: before red, after blue) into `build/rerecord/`. Both folders are untracked.

It exits 1 when a step failed or the gates refused a drop, naming which. `regenerate_all.py` afterwards reads every default stage IDENTICAL.

## The two runners

### `regenerate_all.py` — the one command

The reproducibility standard as a tool: each stage below is a command a cloner can also run alone, each has an identity check against the tracked tree, and one line is printed per stage — `IDENTICAL` / `DIFFERS` / `SKIPPED`, always with why. Nothing on disk moves unless `--write` says so.

```
python tools/regenerate_all.py            # the default: the cheap half
python tools/regenerate_all.py --full     # + the population stages (b), (c)
python tools/regenerate_all.py --list     # the stage table
python tools/regenerate_all.py --suite    # and stage (h)
```

The **default** run is the cheap self-consistency check — (a), (d), (e), (f), (g), a few minutes. `--full` adds the two POPULATION stages, which measure the reference fonts `refdata/fonts.yaml` lists and cost twenty to thirty-five minutes cold; they are the release job, not the per-change one. `--stages` names stages directly and ignores the split.

| id | stage | the command it is | the identity check | when |
|---|---|---|---|---|
| **a** | fonts present and digest-verified | `phene-type fonts check` | every manifest face present, at the digest `refdata/fonts.yaml` records | default |
| **b** | the population artifact | `python tools/regenerate_evidence.py --check` | every row of `verdicts.json` and every entry of `domains.json` is what the 22 probes produce, and every tracked population table regenerates byte for byte | `--full` |
| **c** | the reference subset | `python tools/style_space.py` (if needed) then `python tools/select_subset.py --check` | the selection rule chooses the roles the cache holds, the embedding's two *tracked* outputs regenerate identically, and the calibration record over that subset regenerates byte for byte | `--full` |
| **d** | the ledger's derived values | `phene-type ledger --gate` | every row-read neutral and every `derive:` control re-resolves from the artifact; **0 discrepancies** | default |
| **e** | the shipped genomes | `python tools/generate_genomes.py --check` | each genome is byte-for-byte what its source spec plus the population generate | default |
| **f** | the shipped and draft builds (each genome under `monoline` and `grotesque`, and under its own renderer where that is a third: the serif drafts under `serif`) | `python tools/f7_report.py --drafts` | every `whole` / `hmtx` / `kern` / `otf` digest equals `tests/fixtures/build-digests.json` | default |
| **g** | the standing gates | six tools (`record_population_gates --check`, `phene-type lint --gate`, `evidence`, `validate`, `lint_names`, `check_doc_links`) | each reports what it recorded | default |
| **h** | the suite | `python -m pytest tests/ -q -rs -n 2 -m ""` | green | `--suite` |

Stages are ordered, not a set: nothing later may pass while something earlier differs. Only (b), (c), (e) and (f) have a tracked file `--write` can move.

### `regenerate_evidence.py` — the population artifact

Regenerates `refdata/wide/verdicts.json` and `domains.json` **whole**, from every probe in the registry, in registry order; `--check` asserts object identity with what is tracked (786 rows today). `--no-cache` ignores the per-probe cache, `--remeasure` the per-face ones, `--order` prints the registry, `--bootstrap-order` the corpus-loading probes and the measures the ledger reads.

## Writing a probe

A **probe** measures one question over the reference population and lands its answer as rows. `tools/probe.py` carries everything every probe does the same way: the path bootstrap, the per-face sweep, the `analyze_wide.analyse` call, `official_run()`, `--check` against `replication.py`, the JSON sidecar and `main()`. A probe declares the rest:

```python
import probe

class Taper(probe.Probe):
    module   = "measure_taper"       # its own module name
    batch    = "20-taper"            # the stamp its rows carry
    out      = "taper.json"          # the gitignored sidecar, under refdata/wide/
    landed   = NEW_ROWS              # the measures it means to land
    method   = METHOD                # free-form, published in the sidecar
    domains  = DOMAINS               # measure -> typing, one per landed row
    expected = EXPECTED              # {measure: {role: value}}, the guard's table

    def measure_face(self, profile):
        return {...}                 # {measure: value} for ONE face

PROBE = Taper()
probe.expose(PROBE, globals())       # official_run / main / check / measure_face
```

`measure_face` is the whole contract. Everything else has a default and is overridden only where the probe's own shape needs it:

| what | default | override when |
|---|---|---|
| `profile()` | `measure_settling.SettlingProfile` | a `ProbeProfile`, a `WideProfile` or the raw path |
| `sweep()` | every population face, guarded, empty readings dropped | a second face set (`faces=`), a census (`on_face`) |
| `analyse()` / `analyse_landed()` | readings through the family bar | `keep`/`mode`, or `subset` for rows over a subset of faces |
| `stamp()` | filter to `landed`, add `batch` and `corpus`, sort | `order = "landed"`, `no_face_names = True` |
| `check()` | `expected` over the replication set | the guard compares something other than per-role readings |
| `official_run()` | sweep → analyse → stamp → report → blob | anything else — this is the **escape hatch** |

A module with no `PROBE` is on the escape hatch entirely: it carries a module-level `official_run()` and the runner calls that. `measure_wide2.py` is the one, and says why in its own source.

## The registry

`tools/probe.py`'s `PROBES` is the order the runner runs them in, and where a new probe declares itself. The order matters only for reproducibility, not for meaning: rows are written sorted by measure, every row carries its `batch` stamp, and no row's position says anything. `python tools/probe.py` prints the table.

| tool | what it measures |
|---|---|
| `measure_wide2.py` | the base pipeline: every wide property and every settling property over the population |
| `measure_digit_variants.py` | the open 4 and the barred 7 |
| `measure_probe_batch.py` | l's tail, 1's flag and their bows; the congruence rotation |
| `measure_shape_quality.py` | the shape-quality readings (curvature steps, mirror defects) |
| `measure_five_corner.py` | the corner on 5's bowl |
| `measure_punctuation.py` | the fourteen marks |
| `measure_symbols.py` | the straight marks and the single-line symbols |
| `measure_operators.py` | the maths operators and the two wave marks |
| `measure_brackets.py` | the square brackets and the curly braces |
| `measure_signs.py` | the number sign and the percent sign |
| `measure_asterisk.py` | the asterisk in its five- and six-pointed forms |
| `measure_dollar.py` | the dollar sign |
| `measure_at.py` | the at sign |
| `measure_ampersand.py` | the ampersand |
| `measure_taper.py` | the four pre-registered taper probes |
| `measure_owner_round.py` | the rows the observations asked for |
| `measure_question_tail.py` | the question mark's tail and waist |
| `measure_serif.py` | the serif census: contrast, plateau, bracket, head slope |
| `measure_samples.py` | the sample rows, re-measured over the population |
| `measure_corner_orientation.py` | terminal cut planes at a corner, as ink |
| `measure_terminal_cut.py` | cut tilt at a cardinal terminal |
| `measure_j_tail.py` | the lowercase j's tail |
| `measure_cap_width.py` | every capital's ink width over cap height |
| `measure_ledger_offsets.py` | the centreline rows behind the ink, for the ledger's controls and turn neutrals |
| `measure_seed_queue.py` | the rows the ledger's unmeasured values pre-register |
| `measure_aperture_terminal.py` | the cut plane at the free end of a curve |
| `measure_font_tables.py` | the two dials a face states in its tables: word-space advance, kern maximum |
| `measure_exponent.py` | a bowl's superellipse exponent, off the skeleton |
| `measure_branch.py` | where a bowl branches from its stem, on the medial axis |
| `measure_bowl_density.py` | section b's junction density where a bowl branches from its stem, on the population |
| `measure_junction_sites.py` | section b's junction density at the x's and plus's crossing and the brackets' and braces' vertices, on the population |
| `measure_departure.py` | the angle a stroke leaves its host at, on the skeleton: the arch from the stem |
| `measure_at_mouth.py` | the at sign's mouth: the white gap between its tail's tip and its rising side |
| `measure_shoulder_notch.py` | the shoulder's notch and inner springing on n h m r; the arch's ridge a fifth across, and the springing quadrant it rises in -- centre and exponent -- with the far fifth, on n h u U |
| `measure_arch_crown.py` | the column at which an arch's centreline crowns, as a fraction of the gap between its stems' centres, on n h u: the extreme of the arch's vertical ink runs' midpoints, crown column free |
| `measure_arch_weight.py` | the arch's thickness at the springing run, the crown and the descent, on n and h |
| `measure_terminal_swell.py` | how wide a curved stroke is at its free end -- a ball, a cut or a thinning -- at fourteen terminal sites of c e a r f y j 2 3 5 6 9: the widest disc the end holds, over the lowercase stem |
| `measure_spacing_multipliers.py` | the spacing table: per face, the multiplier on the engine's area that reproduces the designer's sidebearings, per frame (lowercase / capitals and figures) and side class, read with the engine's own body-line reading |
| `measure_junction_angle.py` | where round a ring host a branch leaves it |
| `measure_slab_sites.py` | which structural sites a serif face finishes with a slab -- stem feet, a diagonal's foot under an apex or under a bar, a lone diagonal's ends, an arm's free end off a framed or a spanning stem, a bowl's jaw -- as the ink an end grows over its stroke, in stems, with a pre-registered decision rule; and the jaw's form, whether a face draws the G's inward bar at all and where its jaw tops out |
| `measure_hook_reach.py` | where the double-storey a's hook ends -- its leftmost ink from the glyph's ink left, the reading the terminal-centre row hid on a steep thin terminal -- and the direction of the face that cuts it, from the horizontal and from square to the stroke; and how the r's arm runs into its end, off its outer edge -- the heading into the end, the face that cuts it, how far the terminal hangs below the ink top, and the share of the turn spent over the last quarter of the arm; and how the f's hook runs into its end -- the direction its centreline arrives in, its outer edge's heading over the last eighth of its span, and how far its tip stands past the crest of its outer edge |
| `measure_terminal_end.py` | where the six's head, the nine's and five's tails and the three's two arcs end -- the middle of the face that cuts each, found from the stroke's ink extreme -- as centreline coordinates in the digit's frame, the quantity the corpus's end nodes name; a descending (old-style) figure reads nothing |
| `measure_spine_tangent.py` | the direction of the S's and s's spine CENTRELINE where it crosses its middle, read off the thinned ink -- the quantity the inflection's `tangent:` (`spine.slope`) names, which the ink runs' middles read seven or eight degrees steeper |
| `measure_spine_fullness.py` | how full the S's and s's bowls are: the superellipse exponent of the spine CENTRELINE's crown and base quadrants, read off the thinned ink by `measure_exponent.py`'s quadrant reader -- the quantity `spine.tension` names through `kappa(n)` |
| `measure_spine_lean.py` | how far the S's and s's upper half stands over its lower: the middle of the upper half's ink extent less the lower half's, over the ink width -- positive leans forward, negative back; the reading a lean moves and the side, slope and fullness rows each see only in part; and how far each terminal stands inside the opposite bowl's extreme, the two quantities the offset is made of |
| `measure_two_shoulder.py` | how the 2's head turns into its diagonal, on the thinned CENTRELINE: the sharpest turn over 0.05 of the path's height between the head's right extreme and the diagonal, and where 90 % of that turn is done -- the place the shoulder node of a `junction: tangent` stands |
| `measure_cap_bowl.py` | the shape of a capital's bowl -- B's two, D's, P's, R's: how far each contour (the outer top, the counter's top and bottom, the free outer bottom) runs within 5 degrees of level from the stem's flank, as a share of its reach, and the superellipse exponent of the quarter boxed by the flank and the contour's two extremes |
| `measure_waist_thickness.py` | how thick the B's waist is: the vertical ink between its two counters over the same glyph's top and bottom bars at the same cuts -- one bar shared by both bowls reads 1, two bars stacked a gap apart read more |
| `measure_hook_shape.py` | the column the nine's tail turns at (its ink bottom, by the crest rule the six's crown row uses) and how far the six's head and the nine's tail turn over their last 0.48 of the glyph's height, read off the thinned ink -- a hook that curls tight at its tip turns more there than one that turns evenly |
| `measure_side_upright.py` | how far the six's left side and the nine's right side (the six turned half round) carry within 0.05 of the ink width of upright from their widest point before they turn into the crown or the bottom, read off the ink edge -- a side that turns early stoops the digit over its loop |
| `measure_digit_width.py` | every digit's ink width over cap height, by `measure_cap_width.py`'s own instrument -- the rows the width name the digits share with E and F waited on; the 1 is measured as the guard against its landed row and not landed twice |
| `measure_lc_width.py` | the f's, r's, a's, v's, x's, m's, w's and k's ink width over x-height, by `measure_cap_width.py`'s own instrument -- the rows the f's, the a's and the m's width names waited on, and the k's own; the y is measured as the guard against its landed `y_width_over_x_height` and not landed twice |
| `measure_g_link.py` | the double-storey g's link and loop, on the faces whose g has an eye (`measure_settling.py`'s own test) and a closed loop: where the loop's ink top stands and so the gap the link spans down from the eye, the loop's ink height, its counter's height and aspect, its ink width over the x-height and over the eye's, and the link's least and greatest thickness square to its lean over the middle of the gap |
| `measure_join_nick.py` | the deepest nick in the outline of a b d g p q y G K Q R and the at sign: over every stretch an eighth of a stem long, the smaller of the outline's greatest distances on the two sides of the stretch's chord -- a curve, a corner or a fillet reads 0, a step or a dent cornered on both sides reads up to half its depth |
| `measure_stem_past_bowl.py` | how far a stem's free end stands past where its bowl's outer edge leaves its side, at a b d's foot and p q's top: the spur the join leaves -- 0 where the bowl's edge runs into the stem's end corner |
| `measure_bowl_entry.py` | how a bowl enters its stem at the stem's free end (a b d's foot, p q's top), read on 25 columns outside the stem's edge: the height its centreline crosses the edge at, the angle it crosses at, its thickness square to its course a quarter stem out, and the fitted length of the smoothstep ease that brings it back to its own weight |
| `measure_g_tail.py` | where the single-storey g's tail turns off its stem, on the faces whose g has no eye (`measure_settling.py`'s own test): the top of the superellipse quadrant -- the arc's own model -- fitted to the stem's and tail's outer edge from 0.30 of the x-height to the tail's bottom, in descenders, and how far that edge has left the plumb at half the tail's depth |
| `measure_two_stroke_junctions.py` | TEST-PLAN section b's junction density where only two strokes meet, at 37 sites named by structure (joints, tangents, vertices, apexes): the site located on the ridge -- where two straight runs' fitted centrelines cross, carried onto the ink along the bisector where a tip is cut short of the crossing, or where a stem's ridge leaves its line -- and the reference read on each arm under four rules (longer, heavier, straight, mean); validated against the junctions our own builds declare before the population was read, and amended twice on 2026-12-02 (METHOD) |
| `measure_tail_weight.py` | how heavy a tail is through its turn -- the single-storey g's, the j's and the y's tails, the t's foot, the J's hook, the comma's and the question mark's tails: the thickness along the outer edge's inward normal where that edge first runs at 45 degrees and where it first runs horizontal, over the stem and over the same reading on the o's (the O's) lower right quadrant |
| `measure_junction_ink.py` | which stroke narrows where strokes meet: on the ridge, the arms leaving a node paired into strokes passing through it and strokes ending at it, and each stroke's width square to its course every 0.05 stems out to 3 stems over its own plain run -- the stroke ending at a tee or branch (T, E, F, H, the h's arch, k, K, the R's leg), the stroke passing through it, and both strokes of a crossing (t, f, 4, plus, x, X) -- with a plain stem (l, I) as the control and a decision rule pre-registered on 2026-12-04; amended to read the crossing angle and the 4's section-b density (2026-12-04), the tee angle and section-b density at the T, E, F and H (2026-12-05), and the section-b density at the x's and X's crossings (2026-12-06); amended a sixth time (2026-12-13) to read where the R's leg leaves its bowl -- the ridge meeting over the ink width and the cap height, and where the leg's own line roots from the stem's centreline in capital stems, with a census of what the leg leaves and a control on our builds; `--ours` reads our five shipped builds, `--root` prints the sixth amendment's rows by class and serif subclass, the census, and our builds' read-back and control |
| `measure_open_tail.py` | where the e's and the c's lower terminal ends: its rightmost ink from the ink bottom up to the throat's lower point, over the ink width, and that ink's height over the x-height; the direction it arrives in, from its outer edge's tangent at the tip; and the face that cuts the e's -- the landed `e_terminal_reach` / `e_terminal_height` rows read the throat's rightmost point, which on half the slab faces is the corner under the bar; a control rule on the neutral grotesque and the humanist, pre-registered on 2026-12-05; `--controls` runs it |
| `measure_diagonal_reach.py` | how far a serif reaches past each flank of a diagonal stroke's end on a metric line -- the tops of v w x y V W X Y, the feet of x A X, k's and K's arm and leg -- the INNER wing on the side the stroke leans over (the acute angle) and the OUTER wing on the other, over the frame's stem, read against the stroke's flanks extrapolated to where it ends; four rows (lowercase and capital, inner and outer), each a face's median over its sites, and a census by subclass, head and foot, and site, pre-registered on 2026-12-05; and, site by site, the feet of three limbs, the R's leg (off a curve: no inner wing) and the K's and k's legs (off a straight arm) |
| `measure_comma_tail.py` | where the comma's head stands across the mark -- the right and left ends of its widest ink at or above the baseline, over the ink width -- and how its tail ends: the face that cuts it, its thickness 0.25 stems above the ink bottom, and its width square to its course 0.30 stems behind the tip (fourth amendment, 2026-12-07), each over its thickness where it leaves the head, and that thickness over the head's width; the direction it travels at its tip (off its outer edge) is measured and held back, missing its control on one of the two control builds; the control rule pre-registered on 2026-12-06, `--controls` runs it, `--subclass` prints the serif subclasses' medians |
| `measure_bowl_modulation.py` | how a round stroke's thickness moves around its turn: the stress angle the weight law, tilted, fits around the o and the bowls of a b d p q, the c and the e (thickness on the outer edge's inward normal against the edge's direction, from the free side's extreme to level both ways); the double-storey a's bowl's thickness where its outer edge runs at 45 and 22.5 degrees below its left extreme, over the o's; and the least radius of curvature the a's bowl counter turns at, clear of the stem's join, over the stem; pre-registered 2026-12-10; `--ours` reads our builds with the same instrument (the control: the vertical law reads back at 0 degrees and its own contrast), `--subclass` prints every reading by style |
| `measure_crotch_radius.py` | how round a concave inside corner is drawn, on each face's own outline at its native units (quadratic or cubic, overlaps removed): where a straight stroke ends square on a straight stroke -- the H's crossbar, the E's and F's middle arm, the T's crotch, the t's and f's bar -- and, as their own sites, the branch crotches (the n h m r springing notch, the R's leg, the K's and k's V); a corner's two edges meet at its sharp point, and the reading is the radius of the circular fillet that cuts the corner as far as the outline does from that point, over the stem -- exactly 0 where the outline keeps its corner; an ink trap is counted apart, never as a radius; pre-registered 2026-12-11; `--ours` reads our builds (the control: drawn with the fillet at 0 and 0.30, cubic and quadratic, they read back 0 and 0.30), `--table` prints every site by class and serif subclass with the share of faces drawn sharp |
| `measure_arm_reach.py` | how far the k's and K's arm reaches against the leg: the rightmost x the overlap-removed outline reaches from 0.85 of the x-height (cap height) up to the ink top -- the arm's end, its cut face or serif included -- over the rightmost from the ink bottom up to 0.15 of it -- the leg's -- both from the ink left; two FREE rows, `k_arm_reach_over_leg_reach` and `K_arm_reach_over_leg_reach`, pre-registered 2026-12-14 with a control on our builds (an arm stated at 0.90 and 0.94 of the body reads back within 0.005); `--ours` reads our builds and runs the control, `--table` prints each row by class and serif subclass |

Every probe carries `--check`: a **reproduction guard** that re-measures the replication set (`replication.py`) and compares it with the columns the probe itself records. `--check` is the cheap loop; the expensive one is `regenerate_evidence.py --check` over the whole population.

## Gates and checks

| tool | what it holds |
|---|---|
| `generate_genomes.py` | writes the shipped and draft genomes from their source specs; `--check` asserts each regenerates exactly. A width reads its members' ink rows less the ink the genome's own renderer draws past each body (rule R7, `--rules`), which draws each glyph of a non-grotesque genome once per pass; a member whose class does not draw it alike with its group takes its own `<glyph>@width` (R8) |
| `record_population_gates.py` | the two tier bars, recomputed; `--check` reports whether any recorded bar moved |
| `select_subset.py` | runs a named subset rule (`class-1`, `span-8`) and prints what it selects; `--check` asserts determinism |
| `lint_names.py` | new names against `docs/GLOSSARY.md`; report-only |
| `check_doc_links.py` | every `.md` path a kept document names resolves, or says it is archived |
| `f7_report.py` | F7: builds every genome under `monoline`, `grotesque` and its own renderer and digests the charstrings, `hmtx`, `kern` and `otf` — the inertness gate |
| `describe.py` | renders the corpus back to prose; `--all --counts` is TEST-PLAN gate F1 |
| `readme_figures.py` | draws the README's four figures (the pipeline strip, the styles grid, a number's provenance and the type specimen) into `docs/figures/`, each in a light and a dark file, from the real pipeline, at a pinned genome, renderer and seed; `--check` asserts each regenerates byte for byte |
| `status_table.py` | writes the table at the top of `docs/STATUS.md` between its two markers, each row the reading its command prints (the suite's size by `pytest --collect-only`); `--check` asserts the tracked table is current (release suite) |
| `readme_numbers.py` | writes the README's table of how many numbers the tree holds and where (characters, numbers in the descriptions, ledger rows measured, computed and set by hand, freedoms and how many are shared, one style file's dials) between its two markers, from the loaded corpus; `--check` asserts the tracked table is current |

## Libraries

Imported by the probes; not run on their own.

| tool | what it provides |
|---|---|
| `probe.py` | the probe base and the registry — the contract above |
| `analyze_wide.py` | the verdict rule, the tolerance ladder, `unit_of`, the class tables |
| `measure_wide.py` | glyph geometry, ink runs, the corpus loader every probe shares |
| `measure_settling.py` | the settling profile: transforms, defects, inner boxes |
| `measure_refs.py` | font loading and glyph geometry over a single face |
| `skeleton.py` | the STROKE instrument: centrelines, free ends and meetings, for the questions ink readings cannot answer |
| `measure_pair_gaps.py` | shaped pair gaps and the advance-design grouping |
| `replication.py` | the replication set by ROLE, recomputed from the population — what every `--check` measures on |
| `probe_cache.py` | the runner's per-probe row cache, keyed on the probe's source closure, the font manifest's digest and the engine tree hash. A cache: gitignored, every failure a miss, absent on a clone. `--clear` drops it, `--status` says warm or cold |

## Artifact generators

Each writes a tracked file something else reads. A clean clone rebuilds the file by running the tool.

| tool | writes |
|---|---|
| `measure_population_band.py` | `refdata/wide/population-band.json`, `population-band-classes.json` |
| `measure_population_pairgaps.py` | `refdata/wide/population-pairgaps.json` |
| `measure_counters.py` | `refdata/metrics/counter-areas.json` |
| `measure_slab_weight.py` | `refdata/wide/slab-weight.json`: a slab's depth and reach as powers of the stem, over the manifest's weight instances |
| `measure_diagonals.py` | the measured reference diagonals behind the weight model |
| `calibrate_sidebearings.py` | the spacing engine's class multipliers, and the per-side reading the spacing-table probe uses (the engine's own body-line reading) |
| `calibrate_kerning.py` | the kerning engine's correction |
| `style_space.py` | `refdata/wide/style-space.json` and `docs/research/STYLE-SPACE.md` |
| `fetch_fonts.py` | the population itself — step 1 of the README's setup |

## Instruments

Run by hand, when something has to be looked at.

| tool | what it draws |
|---|---|
| `eval_serif.py` | scores a serif build against serif references, through the public API's own reference seam; `--bar` prints the reading the serif bar (0.75, TEST-PLAN) is held on |
| `serif_specimen.py` | a specimen sheet from a compiled OTF, at a size a serif is visible at |
| `build_site.py` | the web playground, assembled in `build/site/`: the files under `site/` plus the wheel the page installs, built from the tracked files. `python -m http.server -d build/site` serves it; the `site` and `publish` jobs of `.github/workflows/ci.yml` publish it once every check job has passed |
| `fetch_site_engine.py` | the browser engine the page loads, for running it under Node: Pyodide, its packages and CanvasKit at the versions `site/worker.js` pins, in `build/site-engine/` (npm, and the wheels checked against Pyodide's lock file). `tests/test_site_load.py` (release) reads it; `--check` says what is missing; `--pin` also writes `site/engine-digests.json`, the SHA-384 of the two CanvasKit files the worker runs, read from the npm package |
| `specimen_signoff.py` | the eye check that can fail: one sheet per shipped build (every glyph on its metric lines, and kerned text as a text engine sets it), and `--sign` to record a person's sign-off on that build's charstring digest, once per release (`docs/RELEASING.md`); `tests/test_specimen_signoff.py` (release) fails for every build whose outlines are not the signed ones. `rerecord.py` writes the sheets after every outline change, for review |
| `debug_wide_overlay.py` | the measurement canvas: a glyph with its probe's geometry drawn on it |
| `debug_settling_overlay.py` | the same canvas for the settling probes; `measure_settling.py --overlay` calls it |
| `measure_tilde_ends.py` | the plane each end of the tilde is cut on, over the population: the face's tilt from square to the stroke there, the stroke's angle, the face's angle from upright and level and its length over the stroke width, as pooled statistics only (population, class, band of the stroke's angle); `--ours` is its control on our own builds, whose cuts are known. It lands no row and is absent from `PROBES` |
| `measure_centreline_node.py` | the centreline locator: the medial axis of a glyph's ink, and where a branch's own centreline meets its host ring's. **Refused at its own control** — neither the axis's fork nor the branch axis's crossing reproduces our own declared node to the 2° bar (4.8–5.5° at Q, 3.1–10.7 at g's ear, 3.7–18.6 at its link top, 3.5–5.9 at its foot, 34–39 at 6 and 9, where the tangential join states no crossing at all) — so it lands no row and is absent from `PROBES`. `--check` reproduces the control table; the six ledger seeds carry the numbers in their own `refused:` |
