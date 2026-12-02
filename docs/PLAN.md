# Plan: the queue

This file is the queue: the rules that govern work here, and the work still open, grouped and roughly in the order it should be taken.
Each item carries what is wrong or wanted, the readings that define it, and where the code or test that owns it lives.
Landed work is not listed: `CHANGELOG.md` says what shipped and the commit log has the detail.

Readings are taken on renderer `grotesque`, seed 7, unless an item names another; "class" means the genome's declared style class in the reference population, and "sd" that class's standard deviation.
The pipeline for landing a change (probe `--check`, evidence, gates, regenerate, snapshots, release suite) is in `docs/STATUS.md` and `tools/README.md`.

## Rules

Standing rules:

- A description carries no numbers; every magnitude is a ledger row or a genome value.
- Style is keyed by feature and tag, never by letter identity.
- A renderer is a pure function of description plus style values.
- The population bands are the quality bar; a lowered bar is reverted, not argued.
- Every shipped number is reproducible from the reference fonts by anyone who clones.

Decisions that still bind, with their dates:

- Three audiences matter equally: a designer who picks a style and turns dials, an engineer who writes letters or renderers, a researcher who re-derives the numbers (2026-09-14).
- A test that pins an exact published number is a snapshot that warns on drift; the population bands are the failing bar (2026-09-14).
- Font-behaviour tests run in the fast suite; doc-consistency and provenance checks in the release job; no tally pins, commit-hash pins or code-constant audits (2026-09-14).
- Measurement tools stay in this repository, on the shared probe base (`tools/probe.py`) (2026-09-14).
- No character ships with an unmeasured value: a row the population does not settle holds that character back; it is not shipped as a placeholder (2026-09-15).
- The per-alternate and corpus-wide line budgets rise in proportion to the character count; they are guards, not goals (2026-09-15).
- A shape found wrong on a specimen sheet is measured on the population before anything is changed; it is never fixed by solving a dial against it (2026-10-05).
- No dial is solved against a single column that a straight line can hit: read a profile and fit the construction's own model to it, as the arch was (2026-09-28).
- An initial tangent is never read off the medial axis; the ink's outer edge is the instrument (2026-09-25).
- A change that moves a shipped build's outline needs that build's specimen sheet signed again before release (`tools/specimen_signoff.py`; TEST-PLAN's eye-check section) (2026-10-05).
- A change that lowers a recorded bar or a held reading, or lets a glyph's own tier-2 reading fall, needs sign-off with its numbers before it lands, and is recorded in TEST-PLAN with its date and readings (2026-10-01).
- A held reading (an accepted ratchet) may move toward its band and never further from it (2026-11-24).
- The open side of a bracket, parenthesis or brace takes the population's spacing (`spacing.spanning`), not a tighter look (2026-11).

## Needs sign-off before landing

- **The caret's apex.** Its mitre renders 0.067 of cap past its row on the grotesque renderer, above the cap line (`tests/test_grotesque.py`, the ink-anchor test). Either joinery obeys the frame (the renderer truncates a mitre that leaves it, giving a flat top on the cap line 26 units above the row) or a pointed join's reach becomes part of an `ink()` claim (a contract change).
- **The humanist's dots.** `period_dot_fill_ratio` puts the humanist class at 0.862, round (9 of 13 faces); the shipped humanist draws square (`tests/test_dot_family.py`, `DOT_HELD`).
- **E's width name on the sans genomes.** The sans sources still hold `widths.E@width`; the reason (no digit row) no longer holds. Derived, the grotesque's 4 would leave the name and widen; the humanist's hold is the one its descriptions force. Moves shipped builds.
- **The author address in package metadata** (deferred in the publication round; status unverified).

## Measurement queue

- **The k's arm reach.** The arm ends one lattice step inboard of the right limit; its reach over the leg's reads 0.998 on every shipped build against the grotesque class's 0.955 (0.923–0.973) and the population's maximum 0.998. Owed: a probe for `k_arm_reach_over_leg_reach`, landed as a row, and the arm's end placed from it (an `ink()` reach on `arm.end`'s h in place of the lattice step). K's arm stands on the same step and is read by the same probe.
- **A band for tangential forks.** B's `waist.fork` reads 0.881 (neutral-grotesque, both test builds), 0.859 (humanist), 0.701 (demo-contrast) under the `branch` band's 0.95 floor, held in `tests/test_grotesque.py` `TANGENTIAL_FORK_ACCEPTED`. Read the population's B forks with section b's window where the upper bowl leaves the waist bar; the ratchet retires into the band.
- **Section b's window where the strokes meet.** The window is centred on the declared node; since the bowl's entry the band node stands above the crossing, so the single-storey g's and a's bowl junctions read 0.86–0.88 under the branch floor of 0.95, held as ratchets (`tests/test_grotesque.py` `ENTRY_SITE_ACCEPTED`). Read at the skeleton's meeting, as `tools/measure_bowl_density.py` reads the population, with a band for it.
- **The crotch radius.** `FILLET_STEMS` 0.30 (`render/grotesque.py`) is unmeasured. It rounds the R's, K's and Q's crotches and makes the notches at k, K and x; the junction relief (`junction.taper`) leaves a step where a limb re-emerges past its host (K's leg root, k's leg, x's crossing). Leaving every crotch sharp drops 0.0001–0.0008 on dozens of glyphs, so the population's crotch radius and the relief's ink profile are measured first. Moves every branch and tee on every build.
- **The ledger's open envelopes.** Five `unobserved` envelopes in `observations/envelopes.yaml`: `junction.taper_extent`, `positions.bowl_terminal_top`, `spine.inflection`, `terminal.angle`, `bowl.joint_departure`. Read by the ink-height method, as a profile fitted with the construction's own model. The ledger's unmeasured seeds (9, `docs/STATUS.md`) likewise.
- **The eleven placeholder rows of the centreline-locator round.** Refused at the control (misses of 2.6–38° on the shipped builds; a tangential join has no crossing to state). A next design has the medial axis to build on and the tangential join as the thing to beat.
- **A curvature-spike reading on the outer edge**, the measured form of the eye check. Not started.
- **The bar's width.** The population draws `|` thinner than a lowercase stem; it keeps `width: like(l)` because no dial thins one stroke, so its measured width row is published and not consumed.
- **The underscore's spacing.** `____` does not join: the underscore takes the dash's sidebearings (72.6 each side) where most fonts give it none. Measure its advance over the em, or let a description say a mark joins its neighbour. Status unverified.
- **A per-form map for the g in tier 2.** Tier 2 scores the g against a map that mixes both storeys and every class's width (ink width 0.999 x-height geometric against 0.866 grotesque); a per-form or per-class map would judge the single-storey tail.

## Sans styles: open shapes

Each is a shape to measure before it is changed. `CHANGELOG.md`'s known issues carry the same list in plain words.

- **The double-storey g's link** is drawn at a stroke's weight: least thickness 0.978 (test-double-storey) / 0.928 (humanist) of the stem against the class's 0.692 (sd 0.149) / 0.681 (sd 0.096). The `link` role has no weight of its own and `taper:` may only end at a free end, so it wants a weight statement for a stroke both of whose ends meet a host (`tests/test_g_link.py`).
- **The double-storey g's width.** Drawn at b's width (`width: like(b)`), so its loop counter reads aspect 1.65 against 2.07 (sd 0.22) on test-double-storey; the class draws the double-storey g 1.13 × its b (sd 0.055; humanist 1.08, sd 0.036). A width of its own for the form.
- **The double-storey g's loop depth** ends on the genome's descender: loop ink height 0.599, 1.04 sd over the class (−0.421 against −0.395 of the x-height).
- **The g's knee**, a small step where the link's outer edge meets the loop: the branch join's, as at a, R, Q, K and y.
- **G's fold sliver** (`G_outline_nick_over_lc_stem` 0.0080 on neutral-grotesque) turns in steps under the fillet's 6° corner; the nick fill does not see it.
- **The single-storey g** keeps a slight lip where its bowl's bottom meets its stem.
- **demo-contrast's double-storey a** meets its stem low: stem past the bowl 0.462 against the grotesque class's 0.715 (sd 0.133), its crossing 0.172 against 0.215. The a's band and bowl bottom are controls; it wants rows.
- **demo-contrast's d** counter comes to a slight point at the stem.
- **demo-contrast's 2** has a small knob at its bottom left.
- **The f's hook** is short and ends with a small tick on its inside (`hook.end: {h: right, v: level(crown)}`, `corpus/lowercase/f.yaml`). Its inside-envelope fell on every shipped build when the level end landed.
- **The a's hook swell.** The genome carries `a@hook_swell` 0.955 but the renderer draws a swell only on a `teardrop` end; a cut end ignores `finish.swell`. Neutral-grotesque reads `a_hook_terminal_swell_over_lc_stem` 0.83 against the grotesque class's 0.955 (sd 0.063, least 0.838). Drawing the measured swell on every terminal style, flush with the cut, reaches c, f, r, j, y, 2, 3 and 5 too (`tests/test_hook_weight.py`).
- **The a's hook end** lands about 0.015 of the width right of its class mean on every build: the gap between the resolver's nominal ink and the renderer's cut corner. The serif drafts read 0.082 against their class's 0.047 (sd 0.029).
- **The humanist's hook cut** is near horizontal, 79° off square to its stroke (face 29° from horizontal), where its class cuts square (tilt 3.9°, sd 20.1). The shoulder role's `auto` takes the cardinal nearer square; the r's arm shares the dial and is read square, so it wants a rule that tells a mouth's terminal from an arm's.
- **The humanist's tail cut** is perpendicular plus 14°, a sketch value its genome source marks UNMEASURED (`genomes/sources/humanist.yaml`, `terminal_roles.*.angle`); on the t it reads as a slanted slice where humanist faces cut within about 5° of vertical.
- **The five's tail end.** Its h stays on `five_lower_terminal_shear_h_over_ink_width`; at the class's cut centre (humanist 0.034, serif 0.039, grotesque 0.067) the end's cut face leaves the body box, so it wants an `ink()` placement as the a's hook took. Builds read 0.06–0.10, outside one sd on the humanist (+1.4) and the serif drafts (+2.3, +4.5).
- **The six's aperture dial.** `six_aperture_centre` cannot take its class mean (−0.101 folds the head into a claw); from −0.092 to 0.000 the mouth barely answers the openness lever (ink-throat ratio 0.99–1.09 against 1.25), so it stays at +0.010. Under that lever the six's and nine's mouths clamp (1.108, 1.138 against 1.25).
- **Six and nine near the end rule's edge.** `resolve._end_at_its_extreme`: the humanist nine and serif-transitional's six stand 0.93 half-strokes from their lines. demo-contrast's `six_head_turn_deg` is two-valued under sub-unit moves (75.5 or 86.1; 86.1 is 1.4° past its class sd); the joint seed sits where it reads 75.5.
- **The s's spine slope.** Since the spine's waist carries the stem, neutral-grotesque's s reads its spine centreline at 162.24°, 1.10 sd steep of its class (163.1), held as a ratchet (`tests/test_spine_tangent.py` `ACCEPTED`); the s also reads its dial back about 1.9° steep at the grotesque's −15.
- **The s's fullness** on humanist, demo-contrast and both serif drafts stays just outside its class's sd (1.1–1.7), held as a ratchet; a solve on each build's own s would close it.
- **The y's tail, the J's hook, the 5's tail and the e's terminal**: queued for a closer look against the population.
- **Humanist kerning** opens LJ (+19 units), YY (+7), TY and YT (+2) to stop them touching.
- **Humanist spacing.** Lowercase median tip sidebearing 0.103 x-heights against its class's 0.096; why it overshoots, and the round-to-flat balance of the neutral grotesque's spacing. Status unverified (2026-10-19 readings).
- **The cap axis.** The `contrast` axis drives `roles:` only; cap roles are not geared, and a weight axis needs a dial that is not a proxy reading (`corpus/axes.yaml`).
- **The r's arm end.** The end stands on the right limit as its arc's own extreme, so the arc turns from crown to vertical in the last tenth of the width and is cut on the horizontal. `r_arm_end_deg` reads −71.5 (`neutral-grotesque`, `demo-contrast`) / −69.3 (`humanist`) against grotesque −15.4 (sd 13.7) and humanist −19.9 (14.3); `r_arm_cut_face_deg` 1.0 / 0.1 against 83.9 (9.4) and 73.9 (14.9); `r_arm_late_turn_fraction` 0.665 / 0.500 against 0.271 (0.159) and 0.304 (0.154). All three are held in `tests/test_r_arm.py`. Two fixes are measured and need a decision. Ending the arm `level(crown)`, as the f's: in the present language, only the r moves, but the drop leaves its band (0.147 against 0.172, sd 0.014) and the humanist crown column leaves its band (0.896). Continuing the crown's quadrant to the right limit: every reading in band except the grotesque drop (0.1505); it needs `v: solve` on an onward end and the `solve_legs` change below.
- **The r's shoulder notch** reads 0.59 / 0.42 stems against 1.12 (0.15) / 1.04 (0.36): the arm leaves the stem too high. The springing, not the end.
- **`solve_legs` takes the first bracketed root**, which is spurious where two adjacent quadrants of an arc chain mirror each other (the r's spring leg 35 for a natural 113; the 5's tail (42, 112) for (119, 76); the 3's upper end to crown (42, 167) for (131, 112) and lower bottom to end (35, 165) for (121, 109); both quadrants of the single-storey g's tail once its turn is moved). Taking the root nearest the natural legs moves 242 charstrings across the fourteen builds (126 if an exact guess is kept). Measured effects are small where read: the 3's upper terminal-quadrant curvature step 0.25 → 0.14 per stem. Its own subject; needs sign-off for the builds it moves.
- **The single-storey g's tail turn.** `g_tail_turn_over_descender` (`tools/measure_g_tail.py`) reads 0.338 (`demo-contrast` 0.313) against the grotesque class's −0.111 (sd 0.148), and the outer edge's inset at half depth 0.030 against 0.111 (sd 0.015): the turn node is tied to the tail's end, so the stem runs plumb a third of the descender. Branch `g-tail-turn` binds the turn to the row: −0.142 and 0.124, only the g moving, on the ten builds that draw it. Landing lowers two held readings, so it needs a decision: the g's tier 2 (0.4531 / 0.6811 → 0.4452 / 0.6695; `demo-contrast` inside 0.7029 → 0.6896) and `g.bowl.foot` (0.8784 → 0.8493; `demo-contrast` 0.8609 → 0.8498). Against the grotesque class's own single-storey g's the same change rises (0.7623 / 0.9363 → 0.7791 / 0.9562).
- **The single-storey g's left upstroke** rises vertically to a flat cut (left box aspect 0.79 against the grotesque class's 0.585, sd 0.175). Unmeasured as a row.
- **The s's and S's lean under the aperture lever.** `roles.aperture.openness` retracts both terminals along their strokes and the letter leans back: `s_halves_offset_over_ink_width` reads −3 grotesque sd at 1.04 and −16 sd from 1.1 on (`neutral-grotesque` s), where the population's offset is flat across its aperture range. A terminal on a frame limit should move along the limit, which needs its cut plane held at the resolver's stage-5 choice while the lever moves (on the S and on `demo-contrast` the plane flips between horizontal and vertical). It moves s, S and the dollar sign only, and only at openness ≠ 1.
- **The s's and S's upper terminal reach.** The upper terminal stands on the right limit; the class stands it 0.034 (grotesque) / 0.044 (humanist) of the width inside the lower bowl's extreme. The halves' offset reads +0.014 to +0.017 at every weight and width, held in `tests/test_spine_lean.py`: 1.05–1.12 sd on the grotesque s, up to 1.27 / 1.45 sd on the humanist s / S. Wants a probe row for the inset and an `ink_inset` start with the lower end kept on the left limit; it moves the shipped terminal 14–19 units inboard.
- **A low sheared end leaves a step.** On `humanist` (perpendicular plus 14°) the five's tail and the three's lower end, which stand about 0.10–0.14 of cap high, draw a 14-unit vertical step at the cut's inner corner. Renderer cut-end construction; the arcs are clean.
- **The 5's bowl's extreme is G1.** The arc's join at the bowl's right extreme finds no root in `solve_legs`, so the counter's top-right curvature reads 0.92 per stem against the grotesque class's 0.73 (sd 0.07).
- **The 3's upper bowl's widest point.** `three_upper_widest_control` (0.70, hand-set) puts the upper bowl's centreline extreme at 0.693 of ink height against 0.752 (grotesque, sd 0.045) and 0.776 (serif); the waypoint is the arc's extreme and could derive from `three_upper_skeleton_widest_v_over_ink_height`.
- **The three's lower end h** stays on `three_lower_terminal_shear_h_over_ink_width` and reads +1.7 (`humanist`) and +2.2 (`demo-contrast`) class sd; its terminal-end row exists (`three_lower_end_h_over_ink_width`), as the five's does.

## The serif renderer, to shipped

`serif-slab` is offered as a preview and scores 0.69 on the serif measure against a bar of 0.75; `serif-transitional` is not offered (`genomes/draft/`). Its genomes have no tier-2 record against their own class's references.

- **Stroke modulation.** The contrast law reads only the tangent's angle; the pen-angle stress is missing (the serif renderer's docstring). Two stems back the class's 2, 3 and j strokes are about half a stem (2's top 0.56) where ours are 0.85, so c's end reads as a heavy rounded end, not a ball. The transitional draft needs this before it can be offered.
- **The terminal taxonomy**: ball, teardrop and flared. c and s end in flat cuts where slab faces end in a ball or bulb. The a's ball sags slightly, and the balls on f and a curve inward too much.
- **The 9's tail and the 6's head** end at their arc's own extreme and arrive vertical (the slab 9 ends in a vertical stub cut flat); population ends run at about 50°. `tangent: onward` buckled the 9 into a V, because its arc starts at a joint whose direction the loop imposes. Open, with the joint.
- **The far half slab on 1 and 4.** The top band of a 1 or 4 reaches 0.00 stems past the stem's far flank (median over 32 serif faces), where M's and N's outer head wings read 0.84–0.90; ours keep a 0.92-stem half slab there. Nothing structural yet separates it from M's top right, so it wants its own pre-registered probe.
- **Head-serif ticks** at n, h and m (status unverified), and the k/K/x join notches, which are the grotesque body's (see the crotch radius above).
- **The G's lower lip** runs flat into the jaw's foot: the bowl's last quadrant spans 0.15 of cap (`bowl_tangency_control`, six faces) against half the width; a small notch sits where the bowl's end cap meets the upright's.
- **The dots' size.** The drafts draw round dots (`$dot.shape: round`) in the square sub-population's box (1.175 stems wide), so they read small.
- **The 5's width.** The 5 draws 0.676 (slab) and 0.690 (transitional) of cap against 0.620 (sd 0.053): its stem stands 14 units in from its frame, so R7's span clause does not read the flag's slab, drawn 19 units past the frame, as reach (held in `tests/test_class_widths.py`). Reading the ink past the frame or the body, whichever is further out, would count it.
- **A tier-1 adapter for a renderer's reach.** Tier 1 reads a serif draft's skeleton width against ink rows that include slabs (serif-slab 44/76, transitional 48/76; A, H, L, R, U, V read outside).
- **The serif measure** barely separates a sans from a slab: against the slab references the neutral grotesque scores 0.62 (median) to the slab preview's 0.68.
- **Spacing**: the q's right and b's left on the drafts read −0.17 against the class (status unverified, 2026-10-06 reading).
- **The 2's top corner** on the slab draft came from `width: like(E)` taking E's slabbed width; E's width name now derives on the drafts (2 at 0.649 of cap). Status unverified: check the corner on the sheet.
- **The semicolon's comma** has a small notch; `%`, `&`, `@` and `#` are heavy for the face, and the `@`'s inner a is boxy.
- **Slabs on `|`**: the slab-site census settled `/`, `\`, `%` and `[`; whether the bar's ends take a slab is status unverified.

## Showcase renderers: follow-ups

Each its own subject; none started.

- **`roles.bowl.attach_inset` from about 0.30 to 0.49** draws a counter that narrows to a point at the stem (23 units at mid-height at 0.49 on `neutral-grotesque`), and at 0.5 the construction changes to a D on the stem's axis: the counter's side jumps 47 units. Population (`b_bowl_entry_v_over_x_height`): 71 of 72 faces read 0.31 or less; the band's top (0.5645) is one face crossing at 84°, a ring nearly tangent to the stem. Measured proposal: once the straight run-on would pass the bowl's far level, run the end on along its own ring and then square to the axis, and draw 0.5 and above as that ring tangent to the edge; a step of about 25–30 units remains at the switch near 0.30. No shipped value is near the range. Needs a decision between that and documenting the present drawing.
- **`monoline`'s cut trim and the ink-piece guard**, held on branch `held/eight-booleans-monoline-trim-and-guard`. The trim (its half-disc stood on the stroke's direction, not the plane's normal) removes two specks of 22 units² from the s on `neutral-grotesque` and both test styles, one of 13–77 units² from the tilde on four styles and the preview, and 16 units² from the humanist l: 11 `monoline` charstrings, no `grotesque` or `serif` outline. The guard (under topology `preserved`, no more separate ink pieces than the skeleton has connected strokes) fires on nothing in the shipped builds and catches the earlier `roles.aperture.openness` defect, but refuses `monoline` at `stroke_width` 30 (M, 3 pieces) and `broadnib` at `nib_angle` 60 (M, 2 pieces), refuses five test renderers that add a separate piece on purpose, and changes the contract for third-party renderers; with the specks gone the toy brush renderer's s falls under its similarity bar (IoU 0.579 against 0.75), because the comparison registers shapes by their ink's left edge. Needs a decision: both with the tests adjusted; the trim with the guard as a test over the shipped builds; or the guard only for renderers that opt in.
- **The nine at `roles.aperture.openness` 1.24–1.25** leaves 1.7 units² just past its tail's cut corner, where the outer rail curves back over a plane square to the stroke.
- **The grotesque renderer's `_counter_blend`** decides the counter side by summed curvature (`_inner_side`); a bowl whose end curls (the low end of the attach band) can read the wrong side. The blend's bound now drops that wrong-side arc. Recorded, not changed.
- **The eight at `demo-contrast`, weight 1.4, its width at 0.328**: the stroke is heavier than the ring and the upper counter closes into slits (4 regions).
- **`inline` and the eight.** The eight's refusals under dials were the union at the four butt ends where its rings touch, fixed in hygiene; its waist reads 1.025 of its outer bars against the grotesque class's 1.054 (sd 0.092). `inline` still joins the two rings' lines by one geometric rule (`inline._crossings`); a junction at the waist would replace that rule and nothing else. A design choice; behaviour unchanged.
- **The playground's port of the path library** gained containment reads (`containsEach`) for the union's check; their cost in the browser is unmeasured.
- **Known looks** per renderer are in `CHANGELOG.md` and the renderers' docstrings.
- **Not built:** a `ResolvedGlyph` view without `name`, `codepoint` and spelled ids, so a renderer is identity-blind by construction rather than by rule and test; the frame *kind* on `Frame` (RENDERERS §7 row 5); stroke order and pen lifts in the description language, which a convincing handwriting renderer wants.

## Housekeeping

- A per-glyph floor would be a better tier-2 gate than a median over a growing set (status unverified).
- Test-file docstrings may still carry old change labels from before the 2026-09-15 vocabulary pass (status unverified).
