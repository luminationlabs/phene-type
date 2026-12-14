# The description language

Normative. This is the one reference for writing a character description: the grammar, the schema, the ledger a description reads its numbers from, and the genome that styles it. It absorbs what used to be spread across three documents.

Companions: `ARCHITECTURE.md` (the pipeline, `ResolvedGlyph`, the renderer contract, the weight law), `RENDERERS.md` (writing a renderer), `BOUNDARIES.md` (which directory owns which kind of fact), `GLOSSARY.md` (every closed vocabulary, with the trade's word beside ours).

Two worked examples close the document: `Z`, which is as simple as a character gets, and `a`, which uses most of the language.

## 0. Ground rules

1. Descriptions are **declarative data** (YAML). No control flow, no arithmetic, no conditionals, no includes. Anything that computes lives in the resolver, the genome, or the renderer. The expression parser refuses operators outright.
2. Descriptions are **renderer-agnostic**. No renderer names, hints or capability flags in `corpus/`.
3. **No absolute coordinates.** All placement is frame-relative (§1).
4. **A description carries no numbers.** Every magnitude is a ledger row or a genome value, reached through `dof(<feature>)` (§2, §6). A numeral at a placement is a load error.
5. **No invented vocabulary.** Established type-anatomy terms only, each used at its own layer.
6. Unknown keys and duplicate keys are validation **errors**, everywhere.
7. **Style attaches to roles and features, never to characters.** Nothing in the genome is keyed by a character's identity.

### The five layers

| layer | where | what it answers |
|---|---|---|
| 1 TOPOLOGY | character file: `nodes`, `edges`, `counters` | what is this character? (identity, validatable) |
| 2 ROLES | `role:` on edges, `junction:` / `terminal:` on nodes | what is each part, in anatomy terms? |
| 3 PLACEMENT | `at:`, `through:`, `box:` values | where, in a frame-relative space? |
| 4 ALTERNATES | `alternates:`, `default:`, `corpus/alternate-conflicts.yaml` | which alternative constructions exist? |
| 5 STYLE | a genome under `genomes/` | how is all of it styled? |

Layers 1–4 are one YAML file per character under `corpus/`. Layer 5 is a genome. The magnitudes all four layers need live in `observations/`.

## 1. The placement frame

Every position in a description is a point in one normalised frame, but a description never writes a point as a number. It names one — a frame word, a metric line, a relation to another node, a lattice step — or cites a freedom with `dof(<name>)` and lets the ledger or the genome supply the value. A bare numeral such as `v: 0.7` parses, and the resolver would honour it, but the shipped corpus is validated with no magnitudes at all (`description-magnitude` is a load error under the default `validate="full"`); only an outside corpus built with `validate="structural"` may use one. The frame below is what those names resolve to.

- **Vertical `v`**: 0 is the baseline, 1 is the frame top — x-height for `frame: {vertical: x}`, cap height for `cap` — **as ink limits**. A flat feature at `v: top` puts its ink top exactly on the metric line; round extremes overshoot outside the frame by `metrics.overshoot`, which is the renderer's obligation and never appears in a description. A resolved position may fall outside [0, 1] (a descender, an ascender).
- **Horizontal `h`**: 0 is the leftmost and 1 the rightmost **ink** extreme. The physical span is `genome.widths[<name>] × upm` — the BODY the strokes span; ink a renderer draws past it under ARCHITECTURE §7.3 (b), a serif's slab, is the renderer's, and a generated genome reads its class's ink rows less that ink (`tools/generate_genomes.py` R7). Sidebearings are the spacing engine's and never appear here.
- **Every coordinate names its domain.** There are two. `ink(<quantity>)` — *the stroke's outer edge reaches this quantity*. `axis(<quantity>)` — *the centreline passes through it*. The quantity is a `dof()`, a `$role.param` or a metric reference, never a numeral in the shipped corpus. Ten spellings carry their domain in the construct and need no wrapper: the four frame words and the five metric names are **ink**, and so is `ink_inset()`; `centre`, the three lattice steps and `offset()` are **axis**; `on()`, `along()`, `level()`, `solve`, `mirror()`, `{derive: aperture}` and a landmark reference state a **locus** and take the domain of where they land. Everything else — `dof()`, `$role.param`, `{ref:, times:}` — is a bare quantity that says how much and not of what, and **must be wrapped**. An unwrapped one is `placement-without-domain`; a wrapper restating a reading its argument already carries (`ink(left)`, `axis(centre)`) is `domain-longhand`. Both are load errors: one spelling per name.
- Where a stroke must reach a frame extreme, the resolver insets the constructed centreline by half the nominal local weight, so nominal ink lands on the frame. `{h: left, v: top}` is that claim said short.
- **Degenerate h-frames.** A character whose structural h-extent is one stroke (`l`) has a body one stroke wide, so its stem's centreline sits at `h: centre` and its ink spans the frame. `i` looks the same but is not: its widest ink is its tittle, so its body is the dot's — `i` declares the width and `l` is `like(i)`.
- **Nominal ink stays inside the body box.** Every placement must keep `position ± half the nominal local weight` inside `h ∈ [0, 1]` and the flat vertical limits, or every ink-left-aligned measurement misregisters.

## 2. Placement value grammar

A coordinate is one of the forms below. Axis column: which of `h`, `v`, `tangent` it is legal on. Constructs are **string scalars parsed by PheneType**, not YAML structure; a scalar carrying `", "` must be quoted, which is YAML plumbing and never syntax.

| form | axes | domain | what it says |
|---|---|---|---|
| `left` `right` | h | ink | the frame's own ink limit, named |
| `bottom` `top` | v | ink | the same, vertically. Frame-relative: `top` is the capline in a cap frame |
| `baseline` `x_height` `cap_height` `ascender` `descender` | v | ink | a metric line |
| `centre` | h, v | axis | the frame's structural centre, said structurally rather than as a number |
| `horizontal` `vertical` | tangent | — | 0° / 90° |
| `onward` | tangent | — | an arc's end cut from a curve that runs on past it: the quadrant beyond keeps the shape of the one before, and gives the direction (§3.1) |
| `$role.param` | h, v, tangent | — | a registry parameter (§5) |
| *landmark name* | h, v | inherits | a name declared in `landmarks:` |
| `solve` | h, v | derived | determined by the constraint pass, or by the quadrant an onward end is cut from (§3.1) |
| `{ref: <metric>, times: <ref>}` | v | — | a scaled metric reference; one scaling, no nesting |
| `ink(<value>)` / `axis(<value>)` | h, v | ink / axis | the two domain heads |
| `ink_inset(<left\|right>, $classtables.<t>)` / `ink_inset(<left\|right>, dof(<feature>))` | h | ink | the ink edge sits in from that limit by the reach: a class-table value (a BANDED row; the spur reach) or a freedom bound to a FREE row (below) |
| `on(<edge>)` | h, v | derived | this axis solves from that edge's constructed geometry |
| `along(<edge>)` | h, v | derived | this endpoint lies on the **carrier** of its own line edge — the line it already is, continued |
| `crossing(<edge>, <edge>)` | whole `at:` | derived | the node is where those two members cross (§3.4a) |
| `level(<node>)` | v | derived | the same height as that node (or named waypoint) where it finally stands: a target whose height is an `ink()` claim carries the level with it when the ink pass moves it (the f's hook end, `level(crown)`) |
| `mirror(<node>)` | h, v | derived | the image under the enclosing `symmetry:` |
| `above(<ref>)` / `below(<ref>)` | v | axis | one 0.05 lattice step off a fixed reference |
| `beside(<ref>, away: <edge>)` | h | axis | the class crown step off the reference, signed away from that edge's axis; the step's row is an offset over the ink width from the ink centre, so where the genome's renderer draws ink past the body it is placed against that ink (below) |
| `inboard(<left\|right>)` | h | axis | one step inboard of that frame limit |
| `partway(<edge>, <waypoint id>, dof(<feature>))` | h | axis | a share of the clear width between that edge and that waypoint, the share a freedom |
| `offset(<ref>, toward: <left\|right\|bottom\|top>)` | axis of the token | axis | a displacement from the enclosing `symmetry:`'s axis |
| `dof(<feature>)` | h, v, tangent | — | **the one citation form**: there is a freedom here and it is called this |
| `{derive: aperture}` | whole `at:` | derived | the mouth terminal solves from the declared openness (§3.4) |

**`beside()`'s step is placed on the ink (2026-12-09).** The class table's row, `b_crown_offset_over_ink_width`, is the crown's offset from the INK centre over the INK width, positive away from the stem, and a serif face's ink holds its slabs. The body frame does not: a slab at the stem's foot stands past the body on the stem side, so a step taken from the body's centre over the body's width counts that offset twice. The step is therefore placed where the drawn crown reads the row, `h = c + s * r * (W + L + R) / W` with `c = centre + (R - L) / 2W`, where `W` is the body width, `L` and `R` the ink the genome's own renderer draws past the body on each side and `r` the row. The reach is R7's reading (`build.reach.reach_sides`), written by the generator into the genome's `reach:` block for the glyphs a crown step places; a genome with no reach (every sans style) reads `centre + s * r` exactly, as before. On `serif-slab` (renderer serif, seed 7) the population's own probe read b's crown at 0.163 against the class's 0.11, and reads 0.114 after; the transitional draft reads 0.103.

**`ink_inset()`'s reach.** The second argument says how far the ink stands in from the named limit, in frames of the ink width, and comes through one of two doors. A `$classtables.<t>` value is a BANDED row read for the genome's own class (§6.4). A `dof(<feature>)` is a freedom like any other: its binding names a FREE row whose population mean is the neutral, and the genome carries its value as a delta (`tools/generate_genomes.py`'s R0 and R3 land each class on its own mean where the row's class means spread further than its tolerance). Any other reach is refused. **The reach is measured to the end's INK, its cut face included**: at a cut end the outermost ink is the face's corner (a cut plane's half-extent along the axis, `(w/2)·|p·x̂|/|p×u|`), not the stroke's body, and the ink pass moves the centreline until that corner stands at the reach. **An end placed by `ink_inset()` is cut on its limit's plane**, as an end standing on the limit is (ARCHITECTURE §5.2): the plane is decided once, with the end standing on that limit, and held while the ink pass and the aperture lever move it. Both doors start the pass from one first guess: where the end stands on its limit after its inset, moved in by the reach. For a stem that is the reach less a half stem (§3.6's closed form, known before any geometry); for a cut end it is read under the plane just decided. **A reach of zero is the limit itself**: the ink stands on the limit, and the end is placed and cut as `left` or `right` places and cuts it, the rule an `ink()` value landing on a limit already follows (a genome that holds an end on its limit says so in its source, with the reason). The k's and K's arms take the freedom door (2026-12-14): `ink_inset(right, dof(arm_inset))` and `dof(cap_arm_inset)`, bound to `k_arm_reach_over_leg_reach` and `K_arm_reach_over_leg_reach` through the ledger's `derive: 1 - row(...)`, since the leg's ink stands on the right limit and the row is the arm's reach over the leg's. An `ink()` claim there would not do: its pass starts from the target as the centreline, and on an end cut level near the limit the overflow inset pins the corner on the limit each pass, so it does not converge at a reach of 0.95 and over (the k) or 0.97 and over (the K).

`at:` takes three shapes: `{h:, v:}`; a scalar construct placing both axes (`at: solve`, `at: mirror(x)`); or `{derive: aperture}`. It may be omitted only where a `meets: around:` block places the node.

**Rule Zero.** A placement the declared structure already determines — whether authored as a number or re-derived — is an error. Where a position is necessarily equal to one already declared, it is written by *reference* (`on()`, `solve`, `level()`, a landmark) so that drift is impossible, not re-authored so that drift is merely detectable.

**`dof(<feature>)`** takes one name and nothing else. Where its number comes from is `observations/bindings.yaml`'s business (§6), which is what keeps a description free of both numbers and row names. A feature name may be glyph-scoped with `@` (`dof(a@width)`); two characters citing one unscoped feature *is* the statement that they share a freedom. An unbound name is `unbound-freedom`.

**`partway()`** places a point a share of the way across the clear width between an edge and a named waypoint: from the edge's flank that faces the waypoint (its axis plus half its stroke's upright weight) to the waypoint's own near flank (its h less half the upright weight of the edge it lies on). The share is a `dof()`, a freedom bound to a FREE row, so the description says where the point stands relative to two things it already has and carries no number; `partway(stem, side, dof(R@bowl_level_run))` ends the level run of R's bowl a share of the way across its counter. The named waypoint must be placed by its own description (a frame limit, a freedom, a class column): one whose h is `solve`, `on()` or another derived form would need the geometry the placement helps to build, and is refused at resolve. Under a mirror the image runs from the image edge to the image waypoint by the same share. It is a horizontal placement only.

**`offset()`** exists because a reflected axis has no arithmetic. Its anchor is not an argument — there is exactly one symmetry in scope — and its image under the reflection is the same declaration with the token flipped, so one dial moves both readings and they stay mirror images to the unit. Its value must be a reference, and `centre` is not a direction. The generators also write a derived spelling, `reflected(<value>, about: <c>)`, which appears in dumps and prose and is **refused at the corpus surface**.

## 3. The character file

```yaml
letter: <string>          # required. the one character this file describes
codepoint: <int>          # required, e.g. 0x6E
advance_only: <bool>      # optional. true = a metrics-only glyph (space):
                          # no frame, width, default or alternates; no outline;
                          # the advance is genome.spacing.word_space × upm
frame: {vertical: x|cap}  # required unless advance_only
width: <statement>        # required. ONE of:
                          #   like(<glyph>)      as wide as that character
                          #   {cluster: <name>}  a group the population isolates
                          #   dof(<glyph>@width) this character's own freedom
default: <alternate name> # required. used when the genome chooses nothing
alternates:
  <name>:                 # >= 1. each is a COMPLETE structure, never a diff
    tags: [<string>, ...] # optional. how a genome selects it
    width: <statement>    # optional. overrides the character's width for this
                          # form only: width is a property of the FORM
    disabled: true        # optional. described, well-formed, and NO GENOME MAY
    reason: <string>      # SELECT IT -- required with `disabled`, refused
                          # without. The population draws no such form, so
                          # nothing about it can be measured
    nodes: {<id>: <Node>}
    edges: {<id>: <Edge>}         # required, >= 1
    counters: {<id>: <Counter>}   # required, may be empty (i l I)
    terminals: {<id>: <Terminal>} # optional
    landmarks: {<name>: {h|v: <placement>}}   # optional
    symmetry: <Symmetry>          # optional
    relations: [<Relation>, ...]  # optional
    use: [<Use>, ...]             # optional
    construction: <Construction>  # optional; a derived alternate states no
                                  # nodes/edges/counters/terminals of its own
construction: <Construction>      # optional, character level (d from b)
devices: {<name>: <Device>}       # optional
asserts: [<evidence tag>, ...]    # optional
```

A `like()` chain must reach a cluster or a `dof` name that the genome's `widths:` table defines, and may not cycle. `proportion:` is retired and refused by name.

A group is a fact about a CLASS, so a genome may answer one member apart: a `<glyph>@width` entry in its `widths:` table is read before the name the glyph's statement reaches. The generator writes one where the genome's class does not draw that member alike with the rest of its group — the group's mean lies more than one class sd from the member's own row (`tools/generate_genomes.py` R8: on the serif class the S, a narrow letter there, leaves `cap_upright`; on the grotesque class nothing leaves). The description keeps its group and names no class.

### 3.1 Node

```yaml
<node id>:
  junction: apex|vertex|branch|joint|tangent|tee|cross|star
  terminal: ball|flared|pointed|rounded|serif|sheared|teardrop
  at: {h: <placement>, v: <placement>}
  tangent: <direction>
```

`junction:` is **required iff the node's graph degree ≥ 2** and forbidden below it — degree alone cannot tell a branch from a tee, or a joint from a tangent. Every kind implies an exact degree except `star`, five or more strokes meeting at one point (the asterisk's spokes), which is a count and not a shape and is stated as a minimum. `terminal:` is optional on a degree-1 node, defaults to `$terminal.style`, and is forbidden on a junction. `at:` is required except where a `meets: around:` block places the node. `tangent:` — the direction a curve is left in — is legal on a degree-1 terminal of a curved edge. `tangent: onward` is the one value that is not a direction: the end is CUT from an arc that runs on past it, in a quadrant shaped like the one before it, so the end arrives along the curve rather than at its extreme — the form a tail takes that is cut square while still rising (t's). A stated direction (a direction word, `$role.param` or `dof()`) makes the end a CUT end and no extreme of its arc: the arc's other end reads its own limit without it, so a tail cut square past the bowl's side leaves that side the bowl's extreme (the e's `long_tail`, whose tail stands on the right limit beside the bar's right end). It is an arc's word alone (`onward-not-an-arc`), and a mirror leaves it unchanged. An onward end may leave ONE of its two coordinates to `solve`, and then the quadrant beyond keeps the one before it whole -- its two semi-axes, not only their ratio -- so the stroke runs on past its last extreme as the mirror of the turn it made into it, and the solved coordinate is where that quadrant reaches the stated one. It is the end of a stroke cut where its continuing curve meets a limit, not where the stroke chooses to stop: stated on the frame's side with its height solved, the end stands at the height the curve has there. The stated coordinate must lie inside that quadrant (`onward-beyond-its-quadrant`), and both coordinates left to `solve` determine nothing (`solve-without-constraint`). An onward end is never its arc's own extreme: it is cut from a curve that runs on past it, so a waypoint on a frame limit beside it stays the arc's extreme whatever the end's distance from that limit's line (§3.2's free-end rule reads only the ends that are not onward).

Degree counts edge endpoints plus 2 per `through:` reference. A declared kind inconsistent with the degree is an error. Nodes carry no anatomy role: anatomy lives on edges.

### 3.2 Edge

```yaml
<edge id>:
  role: arm|bowl|crossbar|ear|leg|link|loop|shoulder|spine|spur|stem|tail|tittle
  form: line|arc|arch|ring|s_curve      # default per role
  from: <node id>                       # required unless form: ring
  to: <node id>                         # required unless form: ring
  through: [<Through>, ...]             # ordered along the path
  via: up|down|left|right                # which side an arc or arch bulges
  box: {left, right, top, bottom: <placement>}   # form: ring only
  angle: horizontal|vertical|<dof>       # form: line; the centreline direction
  camber: <reference>                    # form: line; curvature as style
  taper: {at: <node id or two>, ratio: <reference>}
  ends: circular                        # form: s_curve; its free-end spans
  meets: <Meets> | [<Meets>, ...]
  same: <Same>
  stack: <Stack>
  symmetry: <Symmetry>
```

Default form by role: `line` for stem, crossbar, arm, leg, ear, spur; `arc` for bowl, tail, link; `arch` for shoulder; `s_curve` for spine; `ring` for loop, tittle.

A `Through` entry is `{node: <id>}` (a junction lying on this edge), a waypoint `{h:, v:, tangent?}`, or the bare word `mirrored`.

Form semantics, all applying the half-nominal-weight frame inset:

- **`line`** — straight; through-nodes must be collinear within 0.02 of the span. `camber:` is the one exception: a signed maximum perpendicular deviation of the centreline from its own chord, over chord length, positive to the left of the chord directed from lower to upper endpoint. `camber:` and `along()` on one edge are refused.
- **`arc`** — one G2 run, no inflection, bulging per `via:` or its waypoints; built as superellipse quadrants (exponent `2 + 4 × squareness`) between constraint points. An arc with no waypoints requires `via:`. A free end (no junction, not a derived mouth, not `tangent: onward`) within half the edge's nominal weight of a `{v: top}` or `{v: bottom}` waypoint's line IS that extreme: the waypoint is dropped, and an arc left with its two ends bulges toward the dropped limit. Kept, the waypoint would turn the stroke through the frame's limit and back to an end already on its line. Which ends that reaches is decided by where the class ends them, not by the letter: the humanist and serif classes end the six's head at the top and the nine's tail at the baseline (`tools/measure_terminal_end.py`), so their sixes and nines draw open; the humanist five's tail ends above its bowl's bottom and keeps the turn. The decision is held while the aperture lever slides a mouth terminal along its stroke. A `{v: top}` or `{v: bottom}` waypoint beside a free end stands no farther along than that end: where its stated column passes the end's (the r's crown on a narrow width), it stands one unit short of the end's column and the stroke turns to its end there. A waypoint above or below both its neighbours and beside neither is the arc's extreme in y whatever their chord says, and one beside both and level with neither its extreme in x. An arc that leaves a ring along the ring's own tangent (`meets: {host: <ring>, tangent: true}`) continues the ring's stroke, so a free end of it that stops short of the ring's side is CUT from a quadrant running on to that side and is not an extreme of its own; bounded by its own arc, the end arrived vertical and curled the hook tight at its tip (the grotesque six's head and nine's tail, `six_head_turn_deg` and `nine_tail_turn_deg`, `tools/measure_hook_shape.py`). An end on the frame's top or bottom line is that line's extreme by the rule above and is not cut. An arc that carries a side of the glyph on past the ring it leaves -- the six's left side up into its crown, the nine's right side down into its bottom -- states that side's extreme as a waypoint on the frame's side, at the height the class measures it, and turns from there: the quadrant stands on the side's own extreme and not on the point where the arc leaves its ring. Leaving the ring along its tangent, such an arc leaves it at the ring's own side or before it in the stroke's travel (the nine's tail leaves its loop a little above the loop's side, already running outward and down), never past it: past the side the ring has already turned in, and a stroke leaving there leans inward from the joint and stoops over the loop -- the six left at 172.2 degrees and now leaves at its loop's side (`six_side_upright_over_ink_height`, `nine_side_upright_over_ink_height`, `tools/measure_side_upright.py`). A waypoint level with the end beside it is the arc's horizontal extreme, whatever the chord around it says: the arc runs out of it along a level run to that end. The j's tail is the case: its end stands on the left limit, `level()` with the tail's own bottom (a waypoint takes an `id:` to be named), so the last quadrant is the whole run from the bottom to the left limit. Placed as the arc's side extreme at a height of its own, the end was pulled inboard half a stroke and that quadrant came out narrower than the stroke's half-weight, folding the inner edge into a slot (24 units wide against a half-weight of about 43 on the neutral grotesque, renderer grotesque, seed 0).
- **`arch`** — two quadrants. It springs from `from:` at `$shoulder.entry_angle` off the through-stroke's tangent, rotated toward the `via` extreme, and rises in a superellipse quadrant of exponent `2 + 4 × $shoulder.squareness` (the population's lowercase arch is BELOW an ellipse here); crown at the `via` frame extreme, at the column `$shoulder.crown` states as a fraction of the way from `from:` to `to:` (the population's lowercase arch crowns past the midpoint, `n_arch_crown_column_over_gap`); then the far quadrant, at `$bowl.squareness`'s exponent, blends into the straight descent at `$shoulder.descent`, entering `to:` parallel to the nearest stem axis, G1 at the blend. The springing quadrant keeps its stated superellipse and the far quadrant meets it G2 at the crown, solving its own crown leg; where it cannot within its leg bounds, the two are solved together and the build names it (`arch-crown-g1`). `$shoulder.spring` (the springing's height) and `$shoulder.descent` (the blend's) are distances from the via-*opposite* extreme, so one pair places n's arch and u's. An arch whose `to:` is a second springing (a degree-2 junction shared with another stroke, the cap U's) is symmetric: the springing quadrant at both ends, the blend at the springing height, the crown at the midpoint (`$shoulder.crown` is not read). A `through:` node on an arch is an attachment point on the post-blend straight run.
- **`ring`** — a closed G2 superellipse kissing the four `box` extremes. A through-node is a locating hint the resolver projects onto the curve, warning past 0.08 of the frame span.
- **`s_curve`** — exactly one inflection; tension per role. An authored interior tangent must lie within the cone of its two adjacent chord directions ±2°; steeper than both forces spurious inflections. `ends: circular` (2026-12-10) says how the spans that run to the edge's free ends are drawn: each is a circular arc for the turn it makes, its legs `(4/3) tan(turn/4)` of the arc's radius and never fuller than the role's tension. It is the one word the key takes, legal on an `s_curve` with at least one free end (`ends-not-an-s-curve`, `ends-without-a-free-end`); without it every span is drawn at the role's tension. The tension is fitted on a full-height S, and a free-end span about one stroke width long gathers its whole turn into its middle at it, tighter than the stroke is wide, so its inner edge folds; a long end span, the braces' arms, keeps its straight run at it. How full a short end span is belongs to the drawing of the glyph, so the description states it: the tilde does, whose end spans are about one stroke width long once each end is inset for its square cut, and nothing else does.
- **`taper:`** — the **one width fact a description may state**. `at:` names the narrow end, or two ends for a tent; `ratio:` is a reference in (0, 1] multiplying the weight law, linear in arc length. Above 1 is refused: the other direction is a different *description*, not a different number. It must terminate at a free end — `$junction.taper` owns the relief where strokes meet, and two mechanisms may not write one stroke's ink. A bare number or a `$role.param` as the ratio is refused by name.

  Where a glyph carries both `taper:` and a `construction:` turning `about: extent`, the image's ink displacement must be **measured at adoption, not predicted**: the arithmetic `(w_top − w_tip) / 2` is a lower bound for a terminal whose ink reaches past its node, exactly zero for a sheared terminal on a near-vertical stroke, and carries no lean of its own. Two glyphs adopt both, and both were measured against a compiled build: **B2 MEASURED: quoteleft** — h −2.53 units, v 0.00. **B2 MEASURED: quotedblleft** — h −2.54, v 0.00. The predicted 20.3 units was an order of magnitude out, which is why the rule says measure it. `tests/test_transform_alternate.py` requires a `B2 MEASURED: <glyph>` line here for every glyph that adopts both.

### 3.3 Meetings — `meets:`

One block per **end** of the member, or a list keyed by distinct `at:`. This is the single block for *how this member's end sits on another member*; it replaced four narrower ones.

```yaml
meets:
  at: <node id> | band(<host edge>, inset: <placement>)   # required
  host: <edge id>
  seat: axis | rail | along | inside   # default axis
  gap: $<role>.<param>             # seat: along only
  placed: node | root              # seat: along only; default node
  share: dof(<feature>)            # seat: inside only, and required there
  tangent: true
  angle: $<role>.<param>
  around: dof(<feature>)
```

- `at: band(...)` generates `<edge>.top` and `<edge>.foot` on the host and needs no `from:`/`to:`; it names its own host, so `host:` beside it is refused. `on(...)` here is refused: `at:` is a node, not a locus. The band's inset is where the bowl's centreline crosses the host's EDGE; a band end short of the bowl's far side's level runs on from there into the host to its axis, where the generated node ends up, and an end beyond it is the bowl's own extreme on the axis (ARCHITECTURE §5.1). **A band node stands on its host edge; where the band's level falls beyond the end at which the host runs on tangentially into another stroke (a `junction: tangent` node the host ends at, with another edge leaving it), the node stands at that end.** The stroke the host hands over to is not the host: the bowl attaches to the stem, not to the tail the stem turns into. Measured 2026-12-02 (renderer-independent, on the population's ink): every face that draws a stem turning into a tail below a band bowl -- the single-storey g, 26 faces -- enters its bowl above the turn, by 0.026 to 0.259 of the x-height, and the band's six lowest entries (`b_bowl_entry_v_over_x_height` 0.044 to 0.062) all come from faces that draw no such stem. Any other level that misses the host is refused as before.
- `seat:` says which **surface** of the host the end sits on. `axis` — the two centrelines converge at the node. `rail` — the member's centreline starts where the host's ink stops. `along` — the member roots along the host's centreline, `gap:` stem widths away (default `$junction.limb_gap`; a limb leaving a bowl along its return, the R's leg, names `$junction.bowl_limb_gap`, whose cap-frame value is bound to `R_leg_root_gap_over_cap_stem`, 2026-12-13). `inside` — the member leaves a dot from within it (below).
- **`placed: root`** (2026-12-13) says the height the `at:` node states is the **root's**, where the member leaves its host, and not the node's own: the node stands the gap back along the host from there. It is an `along` seat's word alone (`meets-placed-off-along`), its host is a `line` (`meets-placed-root-off-a-line`), and the node's height is a stated quantity, not a frame limit or a derived one (`meets-placed-root-unstated`). The resolver seats the node in stage 5's fixed point, as it meets an ink claim: the gap is read on the host's line as built, and the root the seat then draws stands up to one of its walk's 64 samples further along. K and k state it, because the row their joint's freedom is bound to (`K_joint_height_over_body_height`, `k_joint_height_over_body_height`, `tools/measure_wide.py`'s knee) reads where the leg parts from the arm and not where the arm meets the stem. Measured: with the node at the stated height, the stated 0.50 of the cap height drew the knee at 0.649 on the neutral grotesque, 0.07 over the grotesque class's 0.579 and over its maximum 0.622; read at the root, every shipped K's knee reads within half a class sd of its column (renderer per genome, seed 7: grotesque 0.570, humanist 0.538, slab 0.557).
- **`seat: inside`** is for a `tittle` host (a dot's `line`; any other host is `meets-inside-not-a-tittle`). The member's end stands at the dot's **middle**, halfway along the dot's line, where a round dot is widest and a square one is its full width. It is `share:` of the dot's width there -- a `dof()` bound to a FREE row, so the description carries no number (`meets-share-not-a-dof`; `share:` beside any other seat is `meets-share-off-inside`, and an inside seat without one is `meets-inside-without-a-share`). It stands across the dot so that its rail on the side it bulges toward -- its `via:`, or, stating none, the side its far end lies on -- runs on the dot's own rail on that side: the member's centreline is the dot's, displaced by the difference of the two half-widths. Its weight is the law's, scaled so that it is that wide where it leaves; its own modulation and any `taper:` follow along it. The node keeps its junction and its place (the dot's foot): the member no longer stands there, so the node's frame inset is the dot's alone, as at a rail seat. The dot is drawn **whole** at an end every other member of which leaves it from inside -- a round dot as its ellipse, a square dot as its square -- because the stroke stands within it and is no weld; no junction patch is drawn for a member seated inside. A renderer that draws every stroke one width draws the seated stroke as wide as keeps that rail on its own dot's rail. Measured 2026-12-07 (`comma_tail_root_over_head_width_ratio`, `tools/measure_comma_tail.py`): the comma's tail leaves its head at 0.50-0.68 of the head's width by class, and a dot-and-tail comma with a round head is a disc the tail leaves at its lower right; a tail running on from the dot's foot at the dot's width (0.94-0.99 on our builds) has no place for either.
- **One meeting, one stroke.** Two strokes that leave a through-stroke at one place share the stroke there: the second lands on the first (a `through:` node of the first, a `branch`), and they are never two nodes a lattice step apart. Two meetings a step apart draw two bars stacked into one thick one -- B's bowls, left the stem 0.05 of the cap height apart, drew a waist 1.46 bars thick where every class draws one bar (`B_waist_thickness_ratio`, `tools/measure_waist_thickness.py`).
- `tangent: true` — the member leaves along the host's own tangent. There is no `false`: an absent key is the absence of the claim.
- `angle:` — the direction the member leaves in. A magnitude or a `dof` here is refused; the angle is a registry parameter.
- `around:` — where **round a ring host** the member leaves it: degrees counter-clockwise from the host's own right extreme, in the host's normalised frame. It requires a ring host and `seat: axis`, and the node it places states no `at:` of its own. A point on a ring is one freedom, which is why this replaced the two-number ordering hint that used to ride on `on()`.

### 3.4 Counter

```yaml
<counter id>:
  type: closed | open | aperture    # required
  bounds: [<edge id>, ...]          # required: the edges lining the region
  opening: [<node id>, ...]         # open: 1-2 terminals; aperture: exactly 1
  faces: up|down|left|right|up-left|up-right|down-left|down-right
  throat: <placement>               # aperture only
  neutral: <reference>              # aperture only
```

A `closed` counter is the region its `bounds:` enclose **together**: its boundary walk runs along every edge the list names, so where two of them share a stretch the cycle that closes on fewer of them -- the neighbouring counter -- is not this one. B's upper bowl lands on the lower bowl's waist, so its eye is `bounds: [stem, upper, lower]` and its belly `[stem, lower]`.

Counter counts by type are the primary identity discriminator. The `aperture` / `open` distinction is **declared, never inferred**: an `aperture` is a style-governed mouth whose throat the resolver adjusts by `$aperture.openness`; an `open` counter is a structural opening that no style knob may touch. The neutral throat is a **centreline** metric — the distance from the mouth terminal to the nearest point of the boundary centrelines, with the terminal's own edge excluded where the counter has more than one bound.

An `open` counter with **one** mouth terminal (`g`'s and `j`'s tails, `N`'s and `M`'s halves) has no second terminal to close against, so its boundary walk stops where a stroke outside its `bounds:` arrives, and the mouth chord runs from there back to the terminal. One refinement, because the stopping node is not always where the region ends: if that outside stroke runs on past the node and comes **nearer the mouth** than the node is, it is the region's ceiling, and the boundary follows it — on the piece adjacent to the node, up to its nearest approach to the terminal — with the chord running from that point. A chord to the node would cut across white that belongs to the counter (`g`'s tail once its bowl attaches high on the stem: the bowl's underside is the ceiling, and the chord to the attachment left a crescent above it). The reach stops at the adjacent piece because past the next node the stroke belongs to another region. This changes no outline: a counter's boundary is what the evaluators read, not what the renderers draw.

### 3.4a Crossings — `crossing(<edge>, <edge>)`

A letter that crosses itself and closes a counter at the crossing has a problem the rest of the language cannot solve. A closed counter's boundary must cycle through declared **nodes** (§3.4), so the crossing has to be a node; but a node either member reaches is a node either member **bends** to reach, because it joins that member's own constraint set and the curve is re-fitted through it. The counter and the shape are then mutually exclusive.

`crossing(a, b)` is the way out. It places a node at the intersection of the two members' **constructed centrelines**:

```yaml
nodes:
  join: {junction: cross, at: 'crossing(diagonal, bowl)'}
```

Its defining rule is a negative one, and it is checked at load: **the node may not be an end or a `through:` node of either edge it names** (`crossing-node-of-its-own-edge`). That is what keeps the constraint graph acyclic — both members are built knowing nothing of the node — and it is the same sentence as the guarantee: a member that does not know about the node cannot be bent by it.

Three consequences follow, and they are the reason it is its own construct:

- It is derived **later than every other derivation**. The constraint pass (§3.1) solves a node against an edge that is expecting it and knows to leave it out; here there is nothing to leave out, and the answer does not exist until both centrelines are finished. So it is read off them afterwards, in the same pass that cuts them.
- It cuts **both** members at the point it finds. A crossing that cut one would leave a counter's boundary walk no way across, and the counter would be refused as having no cycle. Cutting is not constraining: the cut is applied to the finished curve.
- Uniqueness is not relaxed. No crossing and more than one crossing are both errors, never a silent pick — §2.0's rule for every other derivation. Two members that **meet** at a shared end touch there and do not cross; that is a node both of them name, and not this.

Contrast `use:`'s `crossings:` (§3.7), which reads the same word for a different thing: there the crossing place is one the borrowed device already names, so the consumer's node takes its position by reference. `crossing(...)` is for the case where nobody names it.

### 3.5 Terminals

```yaml
terminals:
  <node id>:
    finish: {plane: auto | on(<metric line>) | vertical | cross-stroke,
             swell: dof(<glyph>@<name>)}
    stop: true
```

`finish.swell` (2026-10) says this free end HAS a swell -- how wide it is at its widest, over the lowercase stem -- and names the degree of freedom whose neutral is its population row (`<glyph>_<site>_terminal_swell_over_lc_stem`). Either key may stand alone. A bare number and a `$role.param` are refused by name: the population draws a terminal's swell per site. The description states where; the genome's terminal style decides how it is drawn: a `teardrop` draws a ball where the swell is wider than the stroke at its neck, and every other end is cut at the swell's width (ARCHITECTURE §5.2) -- except an end that runs straight and level into its cut, and an end of the `tail` role, whose swell and bottom read the same place on the population's short tails; those keep their stroke's width. A `reframe` construction does not carry the swell into its image (C from c): the row is measured on the glyph that declares it.

Two orthogonal facts about one end of a stroke. `finish.plane` is the plane a free end's face is cut on: `auto` is the style chain and is the statement that the plane is *style*; anything else is a claim that the plane is **structure**. `on(<line>)` names the metric line, which is what makes the claim checkable against the node's own `v:`; a bare `horizontal` is refused for exactly that reason, and `perpendicular` is spelled `cross-stroke` because it is a relation to the stroke. `stop: true` says *this stroke stops here*, at a node another stroke also uses — a place the trade draws constantly and names nowhere, and where a device such as a slab serif belongs all the same.

Refusals: an entry naming no node; `stop:` on a free end (already a terminal); `finish:` on a junction member with no `stop:` beside it; an `on(<line>)` the node is not placed on.

## 4. Relations, generators and shared form

### Within one character

- **`symmetry:`** — `kind: mirror|point`, plus `axis:` (mirror; exactly one of h/v) or `about:` (point; both). `maps:` and `generates:` are name maps; `overrides:` restates a coordinate on the generated half. It is what `mirror()`, a bare `mirrored` waypoint and `offset()` resolve against. A bare-number symmetry centre is refused: write `centre`, so that a structural centre *says* it is structural.
- **`same:`** — `as:` (an edge id), `transform: mirror-h|scale|translate`, optional `anchor: centred` and `ratio:`. *This edge is that edge, transformed.*
- **`relations:`** — a list of `kind: widest-at` (`of:`, `v:`) or `kind: width-ratio` (`of:`, `to:`, `value:`). The proportional statements a designer makes in prose, made checkable.
- **`landmarks:`** — a flat symbol table of glyph-local named coordinates, one axis each. A landmark may not reference another landmark: one shared fact is one value, and a landmark needing a landmark is a derivation wearing a name. Reserved names (the metric lines, the frame words, `ink`, `axis`, `centre`, `solve`, `mirrored`) may not be shadowed.

### Across characters

- **`construction:`** — `from: <letter>/<alternate>`, `transform:` (one of `mirror-h`, `mirror-v`, `rotate180`, `reframe(cap)`, `reframe(x)`), `strength: is|like`, optional `about: frame|extent`, `alternates:`, `rename:` and `overrides:`. Whole-character derivation: `d` is `b` mirrored. `is` claims the forms are the same form; `like` claims a neutral construction that a genome may part from.
- **`devices:`** — a named sub-assembly a character owns: `{nodes: [...], edges: [...], ports: {<port>: <node id>}}`. A **port** is where a consumer welds in.
- **`use:`** — `device: <letter>/<device>`, `weld: {<port>: <local node>}`, `share: full|structure`, `strength: is|like`, optional `ports:` (declaring the junction kind a port becomes in this consumer), `as:` (a rename map), `overrides:` and `crossings: {<local node>: <waypoint id>}`. A crossing makes a named waypoint of the device's edge (`crown`, or a generated image by `mirror(crown)`) the consumer's own junction node: the node is declared with its kind and no `at:`, takes the waypoint's placement, and any consumer edge may pass `through:` it. The waypoint's tangent rides on the reference. It is how a stroke crosses a reused part where that part already names the place — the dollar sign's bar through the s's spine. `share: structure` takes the structure without the metrics: structure and metrics are separate claims, and a character may borrow one without the other.
- **`asserts:`** — character-level evidence claims that steer no geometry. The one place a `universal(...)` warrant is written in the corpus.

An override entry carries `h:`/`v:` plus either `evidence:` or `identity: reaches`, never both. Only a number-free value may wear an identity warrant: that is the anti-laundering rule.

## 5. `$role.param` — the parameter registry

`corpus/params.yaml` is the **closed set of parameter names**. An entry declares a name, a type, a stage, a bridge and, for an enum, the words it may take — and **no number at all**. The values are `genomes/base.yaml`'s, which every genome inherits and which must state every registry name. The population envelope each style parameter is judged against is `observations/envelopes.yaml`'s. A class table's rows are `kind: norm` ledger rows.

A parameter enters the registry when it is anatomically shared — *would two characters use it for the same reason?* — or when isolation is needed so that role families vary independently. It leaves when nothing consumes it: no dead entries. A genome naming an unknown parameter is an error.

The role → constructor and weight binding table is normative in `ARCHITECTURE.md` §7.2, in one copy.

## 6. The ledger, the bindings, and the evidence grammar

Three files, one tier, swapped together (`BOUNDARIES.md` §1). They are keyed in three different spaces on purpose: the ledger by **measure**, the bindings by **feature**, the envelopes by **style parameter**.

### 6.1 `observations/observed.yaml` — the ledger

Every row is measured over **the population: the 72 faces** of `refdata/fonts.yaml` whose `roles:` include `population` (`BOUNDARIES.md` §1). Five kinds:

| kind | what it is | required fields | verdict it must carry |
|---|---|---|---|
| `universal` | a numeric fact every observed face draws | `value` | INVARIANT |
| `norm` | a class-indexed fact: one value per style class | `columns` | BANDED |
| `control` | the authored value that renders a measured fact | `aims_at` | — |
| `neutral` | a declared freedom's neutral default | — | FREE |
| `seed` | an honest unmeasured value, on the 0.05 grid | `value`, `settles` | — |

Cross-cutting fields: `derive:` (arithmetic over rows — `row(<key>)`, `row(<key>).class(<c>)`, the four operators — evaluated at load, on controls and neutrals only); `pending:` (the probe that would make the number computable); `reason:` (the residue no probe can close); `refused:` (`{row:, read:, gate|reason:}`, on a seed or an underived control — a refusal with numbers is a result, recorded where the change would have gone). Computed values carry three decimal places.

The loader refuses an unknown kind or key, a neutral stating a value with neither `pending:` nor `reason:`, a control with neither `value:` nor `derive:`, a seed off the 0.05 grid without `projection: true`, and **any row naming a population face** in any field.

Against the measured artifact the checker enforces the verdict each kind must carry — column by column for a `norm` — a `universal`'s value within tolerance of the population mean, and that a `control`'s `aims_at:` names a real row. A `neutral` is never value-checked and a `control` is never compared with what it aims at: a control is legitimately different from the thing it renders. A row no description consumes is an orphan. The seed count is a ceiling that may only fall.

### 6.2 `observations/bindings.yaml` — which row a freedom reads

One entry per feature, in exactly one of four forms:

| form | meaning | genome-settable |
|---|---|---|
| `from: row(M)` | a declared freedom; the row's value is its neutral | yes, via `tunables:` |
| `seed: row(M)` | an unmeasured coarse choice | no |
| `control: row(M)` | the authored value | only with `correction:` |
| `measured: row(M)` | a population fact read straight | only with `by: class` and `correction: genome` |

Modifiers: `by: class` (on `measured:` only — the row is a `norm` and the genome's class picks the column); `correction: genome` on such a binding (the column is the neutral and the genome's `tunables:` delta moves it, set only by an override its source spec states and reasons; read at a terminal's swell and at a placement alike); `claim: free|provisional` with `note:`; `domain:` and `note:` stating the claim about the *use*; `shared_by:` naming the characters expected to share the freedom; `correction:` (an expression over `row()`, `genome()` and `ledger()`, folded by min/max) which the genome generator turns into a delta.

A shared freedom may bind a per-glyph map keyed exactly by `shared_by:`. One dial stays one dial: the genome key is the feature name and the delta reaches each sharer off that sharer's own neutral.

The join runs at load, before derived characters are expanded, so a derived character inherits *values*, never keys. Nothing under `resolver/` or `render/` imports the ledger. The one exception to inlining is `by: class`, which cannot resolve before a genome exists and so resolves at environment-build; a class with no column is an error, never a fall back to a grand mean.

### 6.3 Identity against universal norm

Two different claims, and conflating them is how numbers creep into identity.

**Identity** is topological and **number-free**: cardinalities, role multisets, inflection counts, the metric lines the skeleton reaches, the declared topology and its generators. Violating it produces a **non-letter**. It is not an evidence class and carries no citation tag.

**A universal norm** is numeric and observed in every face of the population. Violating it produces an **unprecedented but legible** letter. It is spelled as a `kind: universal` row plus a `measured:` binding.

What the split forbids: no freedom may sit on a universal-valued quantity — a `dof()` citing an INVARIANT measure is an error; no numbers in identity claims; and an `identity:` warrant may sit in an override's evidence slot only where the placement carries no magnitude. The identity claim is falsifiable: the resolver reports `identity-reach-unmet` when no resolved point comes within the overshoot of a metric the row names.

Steering order: universal > norm > control and neutral > seed. Strongest steering, never binding. Changing a row's kind is a value move: it needs per-genome build evidence and a signature.

## 7. The genome

A genome lives outside every description and, given the corpus, fully determines a font.

```yaml
name: <string>            # required
version: <int>            # required
serif: <bool>             # required   \  the two axes. The CLASS is derived
style: <style name>       # required   /  from them, never declared
renderer: <plugin name>
seed: <int>
axes:    {<axis name>: <t in [0,1]>}    # the shared knobs (below)
metrics: {upm, x_height, cap_height, ascender, descender, overshoot}  # all six
weights: {stem, contrast, cap_stem?, stress?}  # contrast: geared under axes.contrast; stress: degrees, default 0
widths:  {<width name>: <em ratio>,     # keyed by cluster or by <glyph>@width
          <width name>: stems(<k>),     # or k lowercase stems (below)
          scale: <multiplier>}          # optional, default 1.0
roles:   {<role>: {<param>: <value>}}   # the overlay on genomes/base.yaml
cap_roles:      {<role>: {<param>: <value>}}   # cap-frame glyphs only
terminal_roles: {<role>: {<terminal param>: <value>}}  # by the stroke's role
cap_terminal_roles: {<role>: {<terminal param>: <value>}}  # the same, cap-frame glyphs only
alternates: [<tag>, ...]                # the style tags this genome asserts
tunables:   {<feature>: <±delta>}       # the feature-name delta channel
derivations: rotation | mirror | as-declared
counters: {area, tolerance}
spacing:  {method, area, depth, band, word_space,
           x_flat, x_round, x_diagonal, x_open,      # the spacing table
           cap_flat, cap_round, cap_diagonal, cap_open,  # (ARCHITECTURE §9)
           spanning}                             # a delimiter's open side
kerning:  {model, max}
renderer_params: {<renderer>: {...}}
```

`style:` must belong to the declared side — sans takes geometric, grotesque, humanist; serif takes didone, old-style, slab, transitional — and the derived class (`sans/grotesque`, `serif`, …) indexes every class-scoped table and every `norm` row's columns.

`weights.stress` is the angle, in degrees, the weight law tilts a round's axis by (ARCHITECTURE §7.1; positive where the thick strokes lean back, the sign of `o_stress_deg`). It is optional, and a genome that states none draws the vertical axis: 0 is the law's identity, not a style value, which is why it has no default in `genomes/base.yaml`.

`renderer_params.<renderer>.fillet`, under a renderer that draws the grotesque letter (`grotesque`, and `serif`, which draws that body), is the style's inside corner radius in stems: how round the white corner is where a stroke ends on another's side. A genome that states none draws its class's measured value, which is 0 -- a sharp corner -- in every class (`tools/measure_crotch_radius.py`, decision 2026-12-13); a stated radius lies within the population's range, 0 to the median of the six square-tee rows' population maxima (`schema.envelopes.inside_corner_range`), which the rule check holds it to (`inside-corner-outside-population`) and the playground's slider spans.

`alternates:` names **tags**, never characters: for each character the candidates are the alternates whose `tags:` intersect the set; none means the `default:`, more than one is an error. `tunables:` is keyed by **feature**, and the schema admits no character name anywhere. A delta that lands a declarer outside its own observed envelope must be written `beyond-observed(+0.10)` — and a marked delta whose declarers all land inside is equally an error.

### Shared knobs — `axes:`

`axes:` is the one place a genome turns several dials with one number. `corpus/axes.yaml` — the axis registry, beside `params.yaml` — names each axis and the style parameters it **drives**, each with two poles fitted over the observed population. A pole is always stated in the **dial's own units**: where the carrier's envelope binds a row through an `as:` conversion, the registry's generator pushes both poles through that same conversion and keeps the row's raw readings beside them as `measured_at0`/`measured_at1`, so a gearing whose correlate is measured as a complement still drives (a conversion that is not monotone-affine is recorded under `not_driven:` instead). A driven parameter is a role parameter or a genome weight: `contrast` also drives `weights.contrast`, the round's thin stroke over its thick, which the generator writes straight from `o_contrast_h_over_v`; under that axis a genome states no `weights.contrast`, or pins it `off-axis(...)`. A genome states one coordinate per axis and every parameter that axis drives takes

```
value = at0 + t * (at1 - at0)
```

`t = 0` is the 5th percentile of that factor's score over the study population and `t = 1` the 95th, so `[0, 1]` is the **observed** span. Outside it is legal and never silent: `contrast: "beyond-observed(1.3)"`, the same marker a tunable delta outside its envelope takes, and a marker claiming an excursion the number does not make is equally an error.

**Every individual parameter stays tweakable**, and that is the whole point of the escape. A genome that states a driven parameter while its axis is set must say which of the two it means: the pin is spelled `off-axis(<value>)` and wins, and a plain number there is a load error naming the parameter and the marker. `off-axis(...)` on a parameter no active axis drives is equally an error — a marker that can mean nothing stops meaning anything.

```yaml
axes:  {contrast: 0.8}
roles: {spine: {slope: "off-axis(-18)"}}   # this one is mine
```

The gearing runs **at load**, so a geared genome is an ordinary genome everywhere downstream; `api.describe_genome` reports a geared dial with `kind: "axis:<name>"` and its effective value. An axis the registry records but that drives nothing is legal to set and warns, loudly, that it does nothing — an axis that silently no-ops is worse than one that refuses. A genome with no `axes:` block behaves exactly as it did before axes existed.

`widths.scale` is the other shared knob. **It keeps the strokes and scales the white:** a width is drawn `w' = k × stem + scale × (w − k × stem)`, where `w` is the stated width, `stem` is `weights.stem` over `upm` (`weights.cap_stem` when most of the width name's members are capitals), and `k` is how many strokes the name's glyphs hold — the low median, over its members resolved at scale 1, of how many centrelines a horizontal cut crosses, taking the fewest of three cuts at 0.33, 0.45 and 0.57 of the frame height (n and o 2, m 3, i r t 1). `k × stem` never exceeds `w`. The population's condensed members do this: in the two families measured at more than one width, the condensed member's stem is 0.93 and 0.95 of the regular's while its n's counter is 0.68 and 0.88 of it. A plain multiplier over the width, which the scale was before 2026-11-30, narrows a counter by more than the scale says, because the strokes inside the width keep their weight: at 0.7 the neutral grotesque's n counter came out 0.50 of its own, against 0.7 now. The genome's `widths` table stays the stated one, and the resolver draws the scale (`resolver.resolve.drawn_widths`), because a width's strokes are read off the resolved glyphs. `1.0` is the default and the exact identity.

**A width that is a multiple of the stem is stated as one, stays one when the stem moves, and is not a width `widths.scale` scales.** Some bodies are not proportions at all: the i's has to hold its dot, which is 1.175 lowercase stems, and the period's, the colon's and the quotes' hold marks drawn at the stem's weight. Such a width is written `i@width: stems(1.175)`, `k` lowercase stems (`weights.stem`), and its em value is `round(k × stem / upm, 4)` — the arithmetic the generator has always used, so the form moves no outline. `with_params({"weights.stem": …})` re-derives it, `widths.scale` leaves it where the stem puts it, and setting it by hand (`with_params({"widths.i@width": 0.12})`) makes it an ordinary width in ems from then on. `stems(...)` takes a positive number; any other string in `widths:` is a load error naming the width. The generator writes this form for every width it derives from the stem — an `of: stem` override and a width read off a row in lowercase-stem units.

`genomes/base.yaml` is the floor: it holds only `roles:`, states no name, axis or renderer, and builds no font. A registry parameter it does not state is a load error.

A **shipped** genome is generated, from a source spec naming the two axes, the renderer, the tags, the overrides and any shared knobs; every value in the output carries a comment saying which population row it reads or that it is an override, with the measurement that holds it. A hand-written genome with no source spec loads exactly as before: that is the door a third party's own genome comes through.

### Stage tags

Every registry entry declares a `stage:` — `shape`, `presentation` or `validation` — naming the stage whose output expresses its intent. It is a classification, not an isolation guarantee. The guarantee is a short enumerated list of **bridges**, the declared crossings where the resolver may read a presentation parameter, all through one module (`resolver/bridge.py`): `nominal-ink` (the weights, the bowl and crossbar weights, the shoulder taper, the overshoot, the dot width) and `terminal-shear` (the three `$terminal` parameters). No renderer may read a shape parameter; no resolver module may read a presentation parameter except through the bridge; a parameter enumerated bridge-free may declare no bridge. Behaviourally, two genomes differing only in a bridge-free presentation parameter produce byte-identical skeletons.

## 8. The two corpus registries

**`corpus/identity.yaml`** pins what makes each character that character — separately from the descriptions, because a self-derived invariant cannot fail. A row carries counter counts by type, the edge-role **multiset** (duplicates significant: m is `[stem, shoulder, shoulder]`), the terminal count, the centreline inflection count, and `reaches:` — the metric lines the skeleton must touch, which is the one dimension that is not a count and the only thing that tells `n` from `h`, or `l` from `I`.

```yaml
n: {plain: {closed: 0, open: 1, aperture: 0, terminals: 3, inflections: 0,
            roles: [stem, shoulder]}}
a:
  double_storey: {closed: 1, open: 0, aperture: 1, terminals: 2, inflections: 0,
                  roles: [stem, shoulder, bowl, spur]}
  single_storey: {closed: 1, open: 0, aperture: 0, terminals: 2, inflections: 0,
                  roles: [stem, bowl]}
```

**`corpus/alternate-conflicts.yaml`** states which alternates cohere, **keyed by tag**: `when: [tailed]` / `warns-against: [straight_tail]`. A tailed `l` is a finishing-stroke idiom and a straight-tailed `y` is the opposite one; mixing them is a taste failure rather than a topology failure, so it warns and builds.

**A form the population splits on by class is an alternate the genome selects by its class's census.** G's `barless` (2026-11-23) is the worked case: the bowl turns up into a straight upright -- the jaw, the bowl's own end, so one stroke and one weight -- that stops free as the second lip of the counter's mouth, where `plain` rises to a corner and a bar. `tools/measure_slab_sites.py` reads `G_jaw_bar_drawn` on every face (an inward reach over 1.5 cap stems is a bar), and a genome asserts `barless` when fewer than half its class's faces draw the bar: serif 0.088 (3 of 34) does; grotesque 1.00 and humanist 0.62 keep `plain`. The description is number-free and names no style: whether a renderer finishes the jaw's top with a slab is the renderer's own site rule.

```yaml
G:
  plain:   {closed: 0, open: 1, aperture: 0, terminals: 2, inflections: 0, roles: [bowl, arm]}
  barless: {closed: 0, open: 1, aperture: 0, terminals: 2, inflections: 0, roles: [bowl, bowl]}
```

The e's and the c's `long_tail` (2026-12-05) is the second. In `plain` the e's tail is cut where the aperture is as open as the genome says, on the quadrant that closes the ring onto its own side at the bar's height, and the c's lower terminal arrives upright on the right limit. In `long_tail` the tail's end stands on the right limit at a stated height (`axis(dof(e@tail_height))`, `axis(dof(c@tail_height))`), arrives at a stated direction (`tangent: dof(e@tail_direction)`, `dof(c@tail_direction)`), and is cut square to its stroke (`finish: {plane: cross-stroke}`): a structural claim about the form, so the bowl role's style chain, which also finishes C, 6, the question mark and the parentheses, is left alone. The degrees of freedom read `tools/measure_open_tail.py`'s rows, the tail's rightmost ink and its height and the direction its outer edge arrives in. The tail ends on the limit because the population's does: its rightmost ink stands at 0.977 (grotesque), 0.967 (humanist), 0.960 (geometric) and 0.982 (serif) of the ink width, 0.966-1.000 over the six slab faces. Five of those six cut both tails within 10 degrees of square to the stroke. The slab draft asserts the tag; the sans styles are held on `plain` (2026-12-05), byte-identical, until their own move is measured, and the grotesque's own e reads 0.957 against its class's 0.977.

```yaml
e:
  plain:     {closed: 1, open: 0, aperture: 1, terminals: 1, inflections: 0, roles: [bowl, crossbar]}
  long_tail: {closed: 1, open: 0, aperture: 1, terminals: 1, inflections: 0, roles: [bowl, crossbar]}
```

R's, P's and D's `round_bowl` (2026-12-06) is the third. In `plain` the bowl's level runs, at its top and at its waist or bottom, end at `beside(centre, away: stem)`: one class crown step past the frame's centre, a step the class table reads off the lowercase b's crown (serif 0.11). In `round_bowl` they end `partway(stem, side, dof(<letter>@bowl_level_run))`, a share of the clear width between the stem and the bowl's side waypoint (§2), the share a freedom on `tools/measure_cap_bowl.py`'s counter-top rows: how far the counter's top runs within 5 degrees of level from the stem's flank, over its reach. The rows read the serif class running its bowls level for less of the reach than every sans class (R's counter top 0.449 against 0.507-0.621), and the six slab faces at 0.547 (R), 0.515 (P) and 0.399 (D), where `plain` drew the slab draft's at 0.798, 0.702 and 0.659. The slab draft asserts the tag; every other style is held on `plain`, byte-identical, and the sans readings that stand outside their classes (the neutral grotesque's D, the humanist's R, P and D) are queued. B takes it too (2026-12-06). Its level runs at the top and the bottom end `partway(stem, side, dof(B@bowl_level_run))`, where `side` is the lower bowl's side waypoint: the upper bowl's own side is solved by the width ratio, and `partway()` reads only a waypoint its description places. Its waist point, the one node where the upper bowl lands on the lower and the two part, stands `partway(stem, side, dof(B@waist_run))`, so it follows the bowls rather than the frame; its share is a freedom on the upper counter's bottom row. The slab draft holds the two shares where the probe reads its six faces' medians back (upper counter top 0.561 against 0.557, bottom 0.539 against 0.538, where `plain` drew 0.789 and 0.782; the upper outer top 0.698 to 0.568, slab 0.473). The bowls still part tangentially, along the run they share, where the slab faces' part at an angle, and section b's `B.waist.fork` reads 1.124 against the serif tangential-fork ceiling of 1.07 (1.098 before); the angled landing is queued.

```yaml
R:
  plain:      {closed: 1, open: 0, aperture: 0, terminals: 2, inflections: 0, roles: [stem, bowl, leg]}
  round_bowl: {closed: 1, open: 0, aperture: 0, terminals: 2, inflections: 0, roles: [stem, bowl, leg]}
B:
  plain:      {closed: 2, open: 0, aperture: 0, terminals: 0, inflections: 0, roles: [stem, bowl, bowl]}
  round_bowl: {closed: 2, open: 0, aperture: 0, terminals: 0, inflections: 0, roles: [stem, bowl, bowl]}
```

The f's `hanging_hook` (2026-12-06) is the fourth. In `plain` the hook's end stands on the right limit `level(crown)`: the crown is the arc's horizontal extreme beside it, so the last quadrant runs level into the end and the hook stops at its crest's height, still level. In `hanging_hook` the end is `{h: right, v: solve}` with `tangent: onward` (§3.1), the r's arm's end: the quadrant beyond the crown keeps the turn's two semi-axes and the end is cut where it reaches the right limit, so the hook runs on past its crest and comes down into its end. It states no freedom: the end's height and direction follow from the turn, the crown and the limit. `tools/measure_hook_reach.py` reads the split by class: the hook's centreline arrives at its tip at 14.2 (grotesque), -0.4 (humanist) and 2.7 (geometric) degrees and at -18.6 in the serif class (the six slab faces' median -25.9), its tip standing 0.217-0.254 of the ink width past its crest in the sans classes and 0.260 in the serif (slab 0.324). The slab draft asserts the tag and reads -27.5 and 0.342 (plain +11.2 and 0.101); every other style is held on `plain`, byte-identical.

```yaml
f:
  plain:        {closed: 0, open: 0, aperture: 0, terminals: 4, inflections: 0, roles: [stem, crossbar, shoulder]}
  hanging_hook: {closed: 0, open: 0, aperture: 0, terminals: 4, inflections: 0, roles: [stem, crossbar, shoulder]}
```

## 9. What `phene-type validate` enforces

1. **Schema** — unknown keys, duplicate keys, missing required fields.
2. **Graph** — every reference exists; junction kind against degree; line through-nodes collinear; ring edges have no `from`/`to`; `via:` present where required; arch through-nodes on the straight run; ring through-node projection within 0.08 (warning).
3. **Placement** — every value parses; every coordinate carries a domain; ring boxes well-ordered; an aperture counter has exactly one mouth terminal.
4. **Numbers** — no magnitude in a description; every `dof()` bound; every binding's form matching its row's kind; no freedom on a universal value.
5. **Identity** — counter counts by type, role multiset, terminal count, inflection count and reaches match `identity.yaml`, per alternate.
6. **Covariation** — the genome's tag selection satisfies the rules; every `width:` name exists in the genome's table; spacing is solvable (`area < depth × |band|`).
7. **Budget** — the simplicity gate. A *structural line* is every non-blank, non-comment-only line in the selected alternate's body, excluding the alternate-name and `tags:` lines. The caps are in `src/phene_type/schema/validate.py`: 45 per alternate, 8 for a round character, and a corpus-wide total over all 101 characters.

## 10. Worked: `Z`, the whole language at its smallest

```yaml
# Bar, diagonal, bar; two corners.
letter: Z
codepoint: 0x5A
frame: {vertical: cap}
width: {cluster: cap_upright}
default: plain
alternates:
  plain:
    nodes:
      t.l: {at: {h: left, v: top}}
      t.r: {junction: joint, at: {h: right, v: top}}
      b.l: {junction: joint, at: {h: left, v: bottom}}
      b.r: {at: {h: right, v: bottom}}
    edges:
      top:    {role: arm, form: line, from: t.l, to: t.r}
      diag:   {role: leg, form: line, from: t.r, to: b.l}
      bottom: {role: arm, form: line, from: b.l, to: b.r}
    counters: {}
```

Everything here is structure. Four nodes sit at frame limits, which are ink statements, so the resolver insets each centreline by half the local weight and the ink lands on the frame. Two of the four are junctions and say which kind; the other two are free ends and take the genome's terminal style. The diagonal needs no angle: it is the line between two placed nodes. Nothing in the file is a number, and nothing in it selects a style — the arms' weight, the terminals' plane, the stroke width and the body width all arrive from the genome, through `role:` and through `width: {cluster: cap_upright}`.

## 11. Worked: `a`, the hostile case

```yaml
letter: a
codepoint: 0x61
frame: {vertical: x}
width: dof(a@width)
default: double_storey
alternates:
  double_storey:
    tags: [double_storey]
    nodes:
      stem.top:  {junction: joint,
                  at: {h: "ink_inset(right, $classtables.spur_reach)",
                       v: axis(dof(plateau_control))}}
      stem.foot: {junction: joint, at: {h: solve, v: bottom}}
      spur.end:  {at: {h: right, v: bottom}}
      hook.end:  {at: {h: ink(dof(hook_tip_inset)),
                       v: axis(dof(aperture_floor))}}
    edges:
      stem:
        role: stem
        form: line
        angle: vertical
        from: stem.top
        to: stem.foot
      spur: {role: spur, form: line, from: stem.foot, to: spur.end}
      hook:
        role: shoulder
        form: arc
        from: stem.top
        to: hook.end
        through: [{h: centre, v: top}]
      bowl:
        role: bowl
        form: arc
        meets: {at: "band(stem, inset: dof(attach_band_control))"}
        through:
          - {h: axis(dof(a@bowl_crown_reach)), v: centre}
          - {h: left, v: axis(dof(bowl_left_height))}
          - {h: axis(dof(bowl_bottom_control)), v: bottom}
    counters:
      bowl:     {type: closed, bounds: [bowl, stem]}
      aperture: {type: aperture, bounds: [hook, bowl, stem],
                 opening: [hook.end], faces: left}
  single_storey:
    tags: [single_storey]
    construction:
      from: b/plain
      transform: mirror-h
      strength: like
      overrides:
        stem.top: {v: top}
```

Read it as claims rather than as coordinates.

- **`width: dof(a@width)`** — a has a width freedom of its own, glyph-scoped. The binding table says which population row supplies the neutral; the genome may move it by a delta, within the observed envelope.
- **`ink_inset(right, $classtables.spur_reach)`** — the stem's top right is not at a fixed place: its *ink* sits in from the right limit by a class-indexed amount, so a grotesque and an old-style put it in different places from one statement.
- **`axis(dof(plateau_control))`** — a centreline height, declared as a freedom. The `axis()` wrapper is not decoration: without it the same number would mean *the ink reaches this height*, which is a different letter.
- **`h: ink(dof(hook_tip_inset))`** on `hook.end` — the hook's END is stated where the eye reads it, as the leftmost ink of the stroke, and the resolver moves the centreline end until that ink lands there. Its row reads the same leftmost ink on the population. The middle of the ink run at the cut's height, which this placement read before, is not the end: on a terminal that runs out nearly level and is cut near vertically that run's middle stands far right of the tip, so a build sat on its row while its hook stopped a third of the width short.
- **`junction: joint`** on `stem.foot`, and `v: bottom` on both of the spur's ends — the spur leaves the stem's foot as a corner, the way L's arm leaves its stem. `bottom` is an ink statement, so the resolver insets the spur's centreline by half the spur's weight and its lower edge lies on the baseline with the stem's end, at every weight. No freedom places the spur: its height is its weight. (A spur rooted part-way up the stem at a fixed height sank below the stem's foot as the weight rose, and floated above it as the weight fell.)
- **`h: solve`** on `stem.foot` — nothing is stated, because the stem's `angle: vertical` and its top already determine it. The foot is declared a `stop` in the file's `terminals:` block: the stem ends at a meeting, not freely, and a serif's slab still belongs there.
- **`meets: {at: band(stem, inset: ...)}`** on the bowl — the bowl does not start at a node the file placed: it attaches to the stem over a *band*, and the resolver generates the two nodes. The inset is a freedom, so how high and how deep the attachment sits is style. The band says where the bowl's centreline crosses the stem's edge; the a's bowl rises past its far side's level to its lower node, so that end is its own extreme and stands on the stem's axis.
- **The aperture counter** — declared, never inferred, with exactly one mouth terminal and the side it faces. That declaration is what lets `$aperture.openness` open a's mouth without touching the closed bowl beside it.
- **The `single_storey` alternate is not drawn at all.** It is `b`'s form mirrored, with one override, and it is selected by a genome asserting the `single_storey` tag. Its identity row is different from the double-storey's — two terminals, no aperture — and `identity.yaml` holds both.

Eight freedoms, one class table, one registry parameter chain, and not one number in the file.
