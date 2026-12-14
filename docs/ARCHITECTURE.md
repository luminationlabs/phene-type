# PheneType — System Architecture

Status: v0.2 design, normative and implemented. Four genomes compile to OTF.

This document is the contract the implementation is built against; an ambiguity found during implementation is a defect to be fixed *here* first.

Companion documents: `DESCRIPTION-SPEC.md` (the description language, including the constructs, the ledger and the no-magnitudes rule), `RENDERERS.md` (the renderer contract restated for third parties, with a worked example the suite executes), `BOUNDARIES.md` (which directory owns which kind of fact), `TEST-PLAN.md` (the evaluation harness).

Note that §6's resolver stage list is the original pipeline and does not enumerate every stage a `ResolvedGlyph` now passes through — device expansion (`schema/expand.py`), `construction:` and transform derivation (`resolver/derive.py`, `model/constructs.py`), the `on()`/`solve` constraint pass, `symmetry:` generation, and the ledger join (`model/observations.py`, `resolver/bridge.py`). None of them changes the renderer contract: a renderer still receives a `ResolvedGlyph`.

## 1. What PheneType is

An algorithmic type engine. Characters are stored as minimal, abstract, renderer-agnostic **structural descriptions** (not outlines, not fixed vectors). Pluggable **renderers** turn a description plus a **style genome** into finished contours, which are compiled to real OTF fonts and judged — including spacing and kerning — against professional references drawn from the population by a stated selection rule and addressed by role.

Priority order, fixed:

1. Descriptions as simple and minimal as possible.
2. Output quality competitive with popular professional fonts. First benchmark: neutral grotesque sans. Creative variation comes only after the quality bar is provable.

## 2. Pipeline overview

```
corpus (YAML, layers 1–4)        genome (YAML, layer 5)
        \                            /
         v                          v
   +---------------------------------------+
   |  RESOLVER  (pure, deterministic,      |
   |  seedable; applies genome to corpus)  |
   +---------------------------------------+
                     |
                     v  ResolvedGlyph (typed features, font units)
   +---------------------------------------+
   |  RENDERER  (pluggable; any strategy   |
   |  from centerline expansion to full    |
   |  two-sided construction)              |
   +---------------------------------------+
                     |
                     v  RenderedGlyph (contours + advance + edge profiles)
   +---------------------------------------+
   |  OUTLINE HYGIENE (shared, policy-free)|
   +---------------------------------------+
                     |
        +------------+------------+
        v                         v
   SPACING ENGINE            (all glyphs)
   (sidebearings + kerning
    from rendered shape)
        |
        v
   +---------------------------------------+
   |  OTF COMPILER (fontTools FontBuilder, |
   |  CFF outlines, feaLib GPOS kerning)   |
   +---------------------------------------+
                     |
                     v  .otf
   +---------------------------------------+
   |  EVALUATION HARNESS (HarfBuzz shaping,|
   |  rasterization, metrics, specimens)   |
   +---------------------------------------+
```

Hard boundary rules:

- **Corpus is data.** No control flow, no equations, no conditionals in YAML. Anything that computes lives in the resolver, genome semantics, or renderer. (METAFONT died of being a programming language.)
- **The resolver never knows which renderer will run.** There is no renderer name, hint, or capability flag anywhere in corpus or ResolvedGlyph. This is enforced by an API-level test (TEST-PLAN §f1).
- **Style attaches to roles, not characters.** One genome statement styles every character sharing the role: `$shoulder.*` styles the arches of n m h r u together (and, weight-wise, a's hook — the exact reach of each parameter is the role→parameter table in **§7.2 of this document**, not folklore. *Corrected 2026-09-03: this pointed at DESCRIPTION-SPEC §5.2, which does not exist; DESCRIPTION-SPEC §5 itself says the table is normative here, single copy, to prevent drift.*)
- **Spacing comes from rendered shape**, never from the description.

## 3. Package layout

Python 3.12, package name `PheneType`, venv at `.venv`.

```
src/phene_type/
  __init__.py             # __version__ only; imports nothing (see docs/API.md)
  api.py                  # THE PUBLIC SURFACE -- contract: docs/API.md
  cli.py                  # `phene-type validate | build | eval | eval-skeletons
                          #                    | lint | evidence | ledger`
  corpus/                 # package data: the character descriptions (the corpus tier)
    lowercase/            #   one YAML file per character (n.yaml, o.yaml, ...)
    uppercase/
    digits/
    punctuation/          #   the punctuation descriptions (101 glyphs total)
    identity.yaml         #   per-character topology invariants (validation table)
    alternate-conflicts.yaml  # alternate co-selection constraints (tag-keyed)
    axes.yaml             #   the axis registry: shared knobs over the dials
    params.yaml           #   role-parameter registry (names, types, stages,
                          #   bridges, enum words -- and no values)
  observations/           # the observation tier, swapped as one (BOUNDARIES §2.2)
    observed.yaml           the ledger    bindings.yaml  the binding table
    envelopes.yaml          which population row each style parameter is judged
                            against, or the probe that would give it one
  genomes/                # package data: style genomes (the style tier)
    neutral-grotesque.yaml  humanist.yaml
    test-single-storey.yaml  test-double-storey.yaml
    # 2026-09-08: reference-fit.yaml retired by decision
    # (decision of 2026-09-08); this listing named five files, now four.
  model/
    frames.py             # metric frames, coordinate conversion (h/v units -> font units)
    placement.py          # v1 placement values ($refs, symbolic metric refs)
    placement_constructs.py # the v2 placement value forms (DESCRIPTION-SPEC §2)
    expr.py               # the v2 construct mini-language: `head(arg, key: value)`
    evidence.py           # evidence tags: what binds a number to the wide corpus
    observations.py       # the observation ledger's typed rows (DESCRIPTION-SPEC)
    constructs.py         # v2 block constructs: generators, relations, cross-glyph sharing
    description.py        # typed in-memory form of layers 1-4 (frozen dataclasses)
    resolved.py           # ResolvedGlyph and its component types (this doc §5)
    weight.py             # the normative nominal-weight law (this doc §7.1)
    errors.py
  schema/
    loader.py             # YAML -> description.py types, strict (unknown key OR
                          # duplicate key = error; ). Also
                          # `corpus_root()`, `observations_root()`, `ledger_path()`
    loader_constructs.py  # loaders for the v2 block constructs (DESCRIPTION-SPEC §3)
    observed.py           # reader for `observations/observed.yaml` (the observation tier)
    bindings.py           # reader for `observations/bindings.yaml` -- which row each
                          #   `dof(<feature>)` reads, and how it binds
    expand.py             # description-expansion generators (DESCRIPTION-SPEC §4)
    validate.py           # graph well-formedness, identity table, alternate conflicts, budget
    validate_constructs.py # static rules for the v2 constructs (DESCRIPTION-SPEC §§2-4)
    lint.py               # the coarse-vocabulary linter + the F6 census (V2 F4)
    envelopes.py          # tunable declarations and §13.1's envelope machinery
    evidence_check.py     # F5 -- the citation audit, all five dimensions
    ledger_check.py       # F11 -- observation-ledger integrity (DESCRIPTION-SPEC)
    magnitudes.py         # F10 -- the no-magnitudes gate (DESCRIPTION-SPEC §0)
    purity.py             # F13 -- identity-layer purity
    stages.py             # F12 -- stage isolation (DESCRIPTION-SPEC)
  resolver/
    params.py             # base genome ⊕ genome overlay -> parameter env
    derive.py             # stage 4.5: the `on()` / `solve` / `level()` constraint pass
    bridge.py             # the declared crossings: presentation parameters (§5)
    geometry.py           # cubic Bézier primitives used by the form constructors
    curves.py             # form constructors: line, arc, arch, s_curve, loop
    split.py              # edge splitting at through-nodes (this doc §6 stage 6)
    aperture.py           # aperture adjustment (DESCRIPTION-SPEC §5.1)
    resolve.py            # the resolver proper (this doc §6)
    dump.py               # canonical JSON + skeleton SVG for `phene-type eval-skeletons`
  render/
    base.py               # Renderer ABC + registry, RenderedGlyph, EdgeProfile (§7)
    geom.py               # geometry shared by the renderers
    profiles.py           # shared helper: edge profiles from contours
    monoline.py           # strategy A: centerline expansion
    grotesque.py          # strategy B: two-sided construction
  hygiene/
    __init__.py           # union, direction, extrema, reduce, round (this doc §8)
  spacing/
    sidebearings.py       # profile-area method (this doc §9, formula normative)
    kerning.py            # class-residual kerning
  build/
    driver.py             # the pipeline driver: resolve -> render -> hygiene ->
                          # space -> kern -> compile
    otf.py                # fontTools FontBuilder -> OTF (this doc §9)
    hints.py              # CFF private dict: alignment zones, standard stems (§9)
    features.py           # generated .fea for GPOS kern
  evaluate/
    calibration.py        # inter-reference calibration of the shape gates (TEST-PLAN §0)
    raster.py             # deterministic rasterization (fontTools pens + pillow/numpy)
    shape.py              # soft IoU, HD95 (TEST-PLAN a)
    junctions.py          # density checks (TEST-PLAN b)
    spacing_eval.py       # pair-gap comparison via uharfbuzz (TEST-PLAN c)
    rhythm.py             # stem-interval metrics (TEST-PLAN d)
    gates.py              # §a/§b wired for `phene-type eval`, and the report writers
    specimen.py           # PNG specimen sheets
observations/             # the observation tier: observed.yaml, bindings.yaml + the README
                         #   (NOT in the
                          # corpus, NOT in the corpus freeze hash -- BOUNDARIES §2.3)
axes.yaml                 # the style tier: the named latent style axes (DESCRIPTION-SPEC)
tests/                    # pytest; falsification + acceptance
docs/                     # these documents (+ docs/research/, indexed by its README)
refdata/                  # reference fonts + measured metrics (see §11: NOT refs/)
  *.ttf *.ttc *.otf       # the population's own font files: gitignored, none
                          # tracked, and named only by the manifest
  LICENSE-NOTES.md
  metrics/                # calibration + pair-gap + counter-area records
                          # (tracked); the per-role profiles are gitignored
  wide/                   # the reference-data tier: the wide2 population's artifacts + MANIFEST.md
tools/                    # measure_refs.py, the reconstruction fit tool,
                          # describe.py and the probes; not part of
                          # the package
build/                    # output (gitignored): otf, eval reports, specimens
```

*(This block was regenerated from the tree on 2026-09-03 by the documentation status sweep. What it had said was the v0.2 pre-implementation plan: it named three modules that were never written — `model/rendered.py` (`RenderedGlyph`/`EdgeProfile` are in `render/base.py`), `evaluate/refs.py` and `genomes/humanist-sketch.yaml` — and omitted every module the v2, v2.1 and v2.1.1 added, twenty-four of them, including `build/driver.py`, which §9 of this document cites by name.)*

**The `_constructs` halves are not a second generation.** `loader.py` / `loader_constructs.py`, `validate.py` / `validate_constructs.py` and `placement.py` / `placement_constructs.py` are each one module split in two for readability, not an old version beside a new one. The unsuffixed half holds the base forms and the union types; the `_constructs` half holds the named block and placement constructs the language grew later, and the unsuffixed half imports it. Both halves describe the **same** language — a corpus is parsed, validated and resolved through both on every run — so neither can be deleted or "migrated away from". (These three were named `*_v2.py` until 2026-09-14, after the language version whose constructs they carry; the suffix read as abandoned code and was renamed for that reason.)

## 4. Coordinate frames

Two frame systems exist; conversion happens exactly once, in the resolver.

**Description frame** (used in corpus YAML; see DESCRIPTION-SPEC §2). Both axes are **ink-referenced**:

- Vertical `v`: 0 = baseline, 1 = frame top (x-height for `frame.vertical: x`, cap height for `cap`), **as ink limits**: `v: 1.0` on a flat feature means the ink's top edge sits exactly on the metric line. Values outside [0,1] are legal; symbolic refs `baseline`, `x_height`, `cap_height`, `ascender`, `descender` resolve via genome metrics. Overshoot is *outside* the frame: round extremes exceed the frame by `frame.overshoot` (renderer obligation, §7.3); flat extremes land exactly on it. **The flat/round test is the form** (M2-canonized): an extreme touched by any non-`line` form is round; one touched only by `line` forms is flat.
- Horizontal `h`: 0 = leftmost ink extreme, 1 = rightmost ink extreme (the **ink body**). Physical width of the h-span is `genome.widths[<name>] × upm`, directly comparable to measured reference ink widths (refdata per_glyph bboxes). Sidebearings are added by the spacing engine and never appear here. **The width may be overridden per ALTERNATE** (M5, DESCRIPTION-SPEC decision 22): `_make_frame` reads `letter.width_key_of(alternate.name)`, so a alternate that is a different form can be a different width — the tailed l is not one stem wide.

  **How a name becomes a width**. The corpus states `width:`, in one of three forms, and the genome answers the name it is given:

  | form | what it claims | what it costs the genome |
  |---|---|---|
  | `width: {cluster: <name>}` | these glyphs are a group the **population isolates** — the diameter-0.030 agglomeration `tools/measure_cap_width.py::cluster` runs on the reference class puts exactly them in one cluster | one entry, the class's own cluster mean |
  | `width: dof(<glyph>@width)` | this glyph has a **width freedom of its own** | one entry |
  | `width: like(<glyph>)` | this glyph **is as wide as** that one | nothing — it reads the referent's |

  A `like()` chain resolves to a root that is a cluster or a dof; the loader refuses a cycle and a referent that names no character as the corpus parses (`_check_width_graph`), and `_resolve_width_roots` walks each chain once so `_make_frame` never does. The rule is that the relation is the purer essence and `cluster:` is used **only where the population isolates the group** — a cluster is a population artifact whose membership differs between a sans and a serif population (CAP-WIDTH §2.3), while "b is as wide as d" is a statement about the characters. Three groups pass that test in the shipped corpus, and they are CAP-WIDTH's three cap ink clusters. Because the membership differs by class, the genome answers it per class: a `<glyph>@width` entry is read before the name the glyph reaches, and the generator writes one for a member its class does not draw alike with the rest -- the group's mean more than one class sd from the member's own row (`tools/generate_genomes.py` R8; the serif S leaves `cap_upright`, the grotesque class splits nothing). Every reading is the glyph's BODY: the ink a renderer draws past it (§7.3 (b)) is read off its row first (R7).
- **Degenerate h-frames** — > **SUPERSEDED AT M3 (note added 2026-09-03): the centreline is
  > `h: 0.5`, not `h: 0.0`.** DESCRIPTION-SPEC §2 calls this paragraph's
  > rule unconstructible by name and the shipped `i.yaml` writes
  > `h: centre`. The text below is kept as the v0.2 wording; read `h: 0.0`
  > as `h: centre` throughout it. — a glyph whose structural h-extent is a single stem (i, l; the dot of i/j) uses `h: 0.0` for every placement; its body width is `widths.i@width` — i declares it and l is `like(i)`, and since TITTLE-OVERHANG it is one *dot* of ink rather than one stem — and its advance comes entirely from the spacing engine.
- Never absolute coordinates, never a storage grid. A coarse grid may be used by validators/enumerators only.

**Centerlines vs the ink frame.** Descriptions and constructed centerlines are *centerline geometry*, but any centerline passage whose stroke must reach a frame extreme is **inset** by the form constructors so that nominal ink lands exactly on the frame. The inset law (normative; M1-canonized): at a point whose authored position lies on a frame limit, the centerline moves inboard along the limit direction by

```
inset = (w/2) × |sin φ|
```

where `w` is the nominal local stroke weight (§7.1) and `φ` is the angle between the centerline tangent and the limit direction — a horizontal crown under the x-line insets by the full `w/2`; a vertical stem meeting the baseline insets zero. **Cut terminals get no inset** (the cut plane passes through the node, which puts the ink face exactly on the limit). Because the tangent is not known until the curve exists, construction is **two-pass**: build from authored positions, measure tangents, compute insets, rebuild. A position counts as "on a frame limit" when it is **declared in the ink domain** and the value it names is that limit. Every coordinate says which of the two readings it is stated in — `ink(<value>)`, *the stroke's outer edge reaches this*, or `axis(<value>)`, *the skeleton passes through this* — and the frame's nine limit names (`left`, `right`, `top`, `bottom`, `baseline`, `x_height`, `cap_height`, `ascender`, `descender`) are the ink domain's sugar, so `{h: left, v: top}` is `{h: ink(left), v: ink(top)}` said short — and said the only legal way, because the loader refuses a wrapper that restates the reading its argument already carries. A value in `axis(...)` is never on a limit **however its float resolves**, which is what retires the previous rule: it read "on a frame limit" off a coincidence with 0.0 or 1.0, so a genome dial could change what a placement MEANT. A **derived** coordinate — `on()`, `solve`, `level()`, `along()` — states a locus rather than a coordinate and keeps the resolved-value test, because where stage 4.5 puts it is the only thing that can answer the question the derivation leaves open.

The ink domain has **two solvers and the value picks which**. An ink claim on a value that NAMES a frame limit is met by the inset law above; an ink claim anywhere else is met by §3.4/§3.5's measured pass, which drives the element's own measured extreme to the value. The measured extreme is read off the stroke's rails and, at a cut terminal, off the face the cut plane makes, which on a diagonal cut cardinally reaches past the rails (the less-than sign's tips, the circumflex's feet); a join is not read, because a join is not nominal ink (below). An authored numeral is not one of the limits' names — the limits have names, and `three`'s crown waypoint `ink(1.0)` is a *measured* coordinate that happens to sit on the frame top — so it takes the measured pass. The two agree to about 0.01 font units of an upm of 1000 where both apply. At a node shared by a through-stroke and an attaching stroke, **the through-stroke owns the inset** and the attaching stroke joins the through-stroke's *centerline* (branches never inset themselves against the through-stroke's limit). A `loop`'s `box` sides are centerline extremes, except sides lying exactly on frame limits, which are ink limits and are inset by the same law in their outward direction. Interior placements (a spring at `v: 0.72`, a bowl attachment at `v: 0.60`) are true centerline positions and are never inset. Where the review's fix was worded "the renderer places centerlines inboard", the **resolver** performs the inset instead, because `Junction.position`, TEST-PLAN §b's probes, and §f2's skeleton measurements all consume ResolvedGlyph positions and must be true centerline data; a frame-touching pseudo-centerline would be wrong by half a stroke everywhere it matters. The ink-referenced frame itself is adopted exactly; only the owner of the inset differs. Renderers that thicken or thin locally must still keep ink inside the frame (§7.3). (Decision 7.)

**Font-unit frame** (ResolvedGlyph onward): y = 0 at baseline, integer UPM (default 1000) after hygiene rounding; before rounding, floats. Glyph origin x = 0 at the left *body* edge; sidebearings are added by the spacing engine at compile time (hmtx), so renderers and hygiene never reason about sidebearings.

Angles are always measured in physical (font-unit) space, degrees CCW from +x. Description-frame h/v units are anisotropic, so angles are meaningless there; any angle-valued field is resolved after frame conversion.

## 5. ResolvedGlyph — the renderer input

Frozen dataclasses; all sequences ordered deterministically. `segments` is in **declaration order** (§7.3); every other sequence is sorted by id. All coordinates in font units. The resolver has already applied the genome: every number a renderer needs is concrete — renderers read no YAML.

```python
ParamValue = float | str      # str only for enum-valued registry params
                              # (terminal.style, spine.cusp,
                              #  terminal.shear_reference); .
                              # junction.confluence was a fourth until it
                              # was retired (§5.1)

@dataclass(frozen=True)
class Frame:
    upm: int
    baseline: float        # always 0.0; present for clarity
    x_height: float
    cap_height: float
    ascender: float
    descender: float       # negative
    overshoot: float       # overshoot for round extremes, font units, OUTSIDE the frame
    body_left: float       # always 0.0
    body_right: float      # body (ink) width in font units

@dataclass(frozen=True)
class Segment:
    id: str                # "<glyph>.<edge id>" (edge ids, not roles: "n.arch");
                           # a split edge yields "<glyph>.<edge id>#0", "#1", ...
                           # in path order
    parent_edge: str       # the corpus edge id this segment came from ("arch");
                           # equals the edge id when unsplit
    role: str              # anatomy role of the parent edge (13-role enum,
                           # DESCRIPTION-SPEC §3.2, incl. tittle)
    form: str              # line|arc|arch|s_curve|ring (of the parent edge)
    centerline: tuple[Cubic, ...]   # ordered cubic Béziers; continuity per §5.3
    start: str | None      # node id, None only for an unsplit loop
    end: str | None
    style: Mapping[str, ParamValue] # resolved role params relevant to this role
    order: int             # this segment's place in EMISSION order —
                           # 0-based, dense, unique within the glyph, and equal
                           # to its index in ResolvedGlyph.segments (§7.3)

@dataclass(frozen=True)
class Junction:
    id: str
    kind: str              # taxonomy in §5.1
    position: tuple[float, float]   # true centerline position
    members: tuple[JunctionMember, ...]   # sorted by segment id
    style: Mapping[str, ParamValue]       # resolved junction params (taper,
                                          # taper_extent, ink_trap, limb_gap)

@dataclass(frozen=True)
class JunctionMember:
    segment: str           # segment id
    which_end: str         # "start" | "end" — ALWAYS an end: the resolver has
                           # split every edge at its through-nodes (§6 stage 6),
                           # so a through-stroke contributes two members (its
                           # incoming segment's end and outgoing segment's
                           # start), each with its own tangent
    tangent_deg: float     # direction of travel ALONG THE MEMBER SEGMENT,
                           # pointing AWAY from the node (M1-canonized)

@dataclass(frozen=True)
class Terminal:
    id: str
    style: str             # taxonomy in §5.2
    position: tuple[float, float]
    direction_deg: float   # tangent at the end, pointing OUT of the glyph
                           # (away from the stroke body; M1-canonized)
    shear_reference: str     # resolved: perpendicular | horizontal | vertical (§5.2)
    shear_angle_deg: float   # resolved deviation from the shear_reference plane
    segment: str           # owning segment id
    which_end: str         # "start" | "end"

@dataclass(frozen=True)
class BoundarySpan:
    segment: str           # segment id
    t0: float              # curve-parameter interval on that segment's centerline,
    t1: float              # walked in boundary order (t0 > t1 means reversed)
    side: str              # "left" | "right" — which offset side of the centerline
                           # faces the counter, in the segment's own direction

@dataclass(frozen=True)
class Counter:
    id: str
    type: str              # "closed" | "open" | "aperture" (DESCRIPTION-SPEC §3.3)
    boundary: tuple[BoundarySpan, ...]   # ordered walk around the region
    opening: tuple[str, ...]             # terminal ids at the opening (open/aperture)
    mouth_chord: tuple[tuple[float, float], tuple[float, float]] | None
                           # the closing chord of the opening: between the two
                           # mouth terminals (two-mouth open); terminal-to-
                           # throat-point (aperture, DESCRIPTION-SPEC §5.1); for
                           # a SINGLE-mouth open counter (g's tail), from the
                           # mouth terminal to the first node along the boundary
                           # walk at which an edge not in the counter's bounds
                           # attaches (M1-canonized; TEST-PLAN §f0 needs it).
                           # None for closed.
    faces: str | None      # 8-way compass direction (open/aperture only)

@dataclass(frozen=True)
class StyleSlice:
    stem_width: float       # font units, vertical reference stroke
    contrast: float         # horizontal/vertical weight ratio (<=1 for grotesque)
    stress: float = 0.0     # weights.stress: a round's axis tilt, degrees (§7.1)
    params: Mapping[str, Mapping[str, ParamValue]]  # full resolved role-param env
    counters: Mapping[str, float]   # genome counter-regulation params
                                    # (DESCRIPTION-SPEC §6: area, tolerance;
                                    # was cited as §9, which is the n
                                    # demonstration -- corrected 2026-09-03)
    renderer_params: Mapping[str, ParamValue]  # genome renderer_params[<renderer>],
                                    # injected by the pipeline driver, NOT the resolver

@dataclass(frozen=True)
class ResolvedGlyph:
    name: str
    codepoint: int | None
    frame: Frame
    segments: tuple[Segment, ...]
    junctions: tuple[Junction, ...]
    terminals: tuple[Terminal, ...]
    counters: tuple[Counter, ...]
    style: StyleSlice
```

Notes:

- `Cubic` is `((x0,y0),(c1),(c2),(x3,y3))` — one cubic Bézier in font units.
- Because edges are split at through-nodes, **every junction is at segment ends** and `Counter.boundary` can reference exactly the sub-stroke that lines the region (n's open counter is bounded by the *below-spring* stem segment, expressible as that split segment's span). Role-level styling and the identity role multiset use `parent_edge`/`role`, which splitting preserves.
- `Counter` regions are geometrically identifiable (boundary walk + mouth chord close the region), so renderers can regulate counter areas and the evaluation can locate e's eye vs its aperture even though both share edges .
- `renderer_params` is the one renderer-aware field, populated by the pipeline driver *after* resolution (the resolver emits it empty).

### 5.1 Junction taxonomy (closed enumeration, v0)

| kind      | degree | meaning | examples |
|-----------|--------|---------|----------|
| `tangent` | 2 | smooth continuation between two segments (G1 at least) | g's stem into its tail turn; j stem into tail |
| `joint`   | 2 | two segments meet at an angle | z bar/diagonal, E, L; e bar-right into bowl; a stem-top into hook |
| `apex`    | 2 | two segments meet at a point, pointing up | A top, M outer tops, middle peak of w |
| `vertex`  | 2 | two segments meet at a point, pointing down | v bottom, w bottoms, M middle |
| `branch`  | 3 | a stroke springs from a continuing stroke | n/m/h/u arch from stem; b d p q bowls; a bowl attachments |
| `tee`     | 3 | a stroke abuts another transversely (no crossing) | e crossbar into bowl left; E arms into stem |
| `cross`   | 4 | two strokes cross | x, t and f crossbars over stems |
| `star`    | 5+ | five or more strokes meet at one point | the asterisk's spokes |

**`star` is the eighth row, added with the asterisk** (Phase 8 batch 6). It is the one kind stated as a minimum, because its sentence is a count and not a shape. The renderers do not taper it: measured at the reference asterisks' centres with TEST-PLAN §b's window, the population carries 1.73 (five-pointed, 45 faces) and 1.82 (six-pointed, 27) times a plain spoke's ink there — five or six strokes overlapping, un-thinned — and that spread (0.61–2.90) is the band `evaluate/junctions.py` holds the kind to.

**`confluence` was the ninth row and is retired** It read *"several strokes converge near one point and the renderer resolves the meeting optically"*, and it was the one kind that did not say what its own meeting was: its geometry was delegated to a genome word, `$junction.confluence: point | offset`. A member's seat is a fact about that member, so the corpus states it — `meets: {seat: axis | rail | along}`, §5.1 below — and there is nothing left for a kind to delegate. The five nodes that carried it are `branch` now (K, R and k at the joint; Y and y at the crotch): at each of them a stroke springs from a continuing stroke, which is the `branch` row's own sentence, and the renderer already treated the two identically — `TAPERED_JUNCTIONS` and `FILLETED_JUNCTIONS` list both, `SYMMETRIC_JUNCTIONS` neither — so no ink moved. `degree()` does not count a member whose `meets:` seats it `along`, because such a member roots on another member's centreline and is not at the meeting: that is what lets K's `joint` declare `branch` at degree 3 where the declared graph has four edges at it.

Renderer obligations per kind (what "print quality" requires):

- `branch`/`tee`/`cross`: junction tapering — thin strokes where they meet. Magnitude `$junction.taper`, falloff distance `$junction.taper_extent` (in stem widths; ) — both genome values, so the difference in joint character between two grotesques is style data, not renderer source code. The measured target: professional grotesques carry 13–17% less ink at the n/m/h/u branch than a naive boolean union (the v1 fit-set metrics record: pro darkness 1.11–1.16 vs naive 1.33–1.34); TEST-PLAN §b scores this. Which strokes thin is measured (`tools/measure_junction_ink.py`): at a tee or branch only the stroke that ends at the node, except a straight stroke ending square on a straight stroke (the T's stem, the H's bar, the E's and F's arms: the population holds it at its plain width, 2026-12-05; `grotesque.ends_square`); at a `cross` both strokes, except where two straight strokes cross square (the 4, t, f, plus: the population holds both at their plain width there, 2026-12-04; `grotesque.crosses_square`). Deep apex/vertex cuts at heavy weights; ink-trap notches are reserved (`notch`, v0 = 0).
- A **band bowl's entry** (a `bowl` member at a node a `band(...)` generated; the resolver marks those junctions with the bowl's `entry_weight` and `entry_reach`, and no other): in place of the junction taper at that end, the bowl is `$bowl.entry_weight` stems thick where its centreline crosses the stem's edge, held into the stem and eased back to its own weight over `$bowl.entry_reach` stems of arc (the population's `b_bowl_entry_weight_` and `_reach_over_lc_stem`, tools/measure_bowl_entry.py); and its counter leaves the stem along the stem's edge, on one arc tangent to that edge and to the bowl's counter-side rail where the bowl crosses it. The arc's radius grows without bound as the bowl turns toward the stem's direction, so its tangent point, which lies on the stem's edge, may not pass the stem's own end; a corner whose arc would is left to the bowl's rail (`grotesque._counter_blend`). On a bowl whose two ends meet on the stem's axis (`grotesque._ends_meet`), its two blends into the edge meet and do not cross: where the upper end's would touch the edge past the lower end's, both turn parallel to the edge at one point, at one distance from it, so the counter stays round through the meeting and runs square onto the axis from there (`grotesque._met_blends`); as the bowl comes to stand tangent to the edge, the meeting becomes the ring's own inner rail. On such a bowl the counter side is the rail standing clear of the stem where the bowl crosses its edge (`grotesque._entry_inner_side`), and a junction patch at the point where its two nodes stand together is taken as its hull where its sides cross. A bowl whose ends reach the axis apart keeps its two blends as before, crossing or not. The geometry the entry stands on is the resolver's (§5.1 `meets:`, the band).
- **No nick at a join.** Two corners of opposite hand closer than an eighth of a stem along the union's outline are a step the population does not draw (every class mean of `*_outline_nick_over_lc_stem` under 0.0005 of a stem); the crevice is ink, bridged from the convex corner by the line supporting the far side, no further than a quarter stem, before the fillets.
### 5.1 How a member meets — `meets:`

Everything above places a junction's members at one point: the node. That was once said six ways in the corpus and a seventh in the genome, each answering the same question — *where does this member's end sit relative to the host, and at what tangent?* One block on the **member's own end** answers it now:

```yaml
meets:                                            # one block, or a LIST of them
  at:      <node> | band(<host>, inset: <dof>)   # which end, and where it sits
  host:    <edge>                                 # the edge it abuts
  seat:    axis | rail | along | inside           # default: axis
  share:   dof(<feature>)                         # `inside` only
  gap:     $<role>.<param>                        # `along` only
  placed:  node | root                            # `along` only
  tangent: true                                   # leaves along host's tangent
  angle:   $<role>.<param>                        # degrees off the base
  around:  dof(<feature>)                         # WHERE ROUND a ring host
```

**The band is where the bowl crosses its stem's edge.** `band(<host>, inset:)` places the height at which the bowl's CENTRELINE crosses the host's edge (`$bowl.attach_inset`, the population's `b_bowl_entry_v_over_x_height`). The band's two nodes stand on the host; a level beyond the host's end at a `tangent` junction that hands the host on to another stroke puts the node at that end (`resolve._band_handover`, DESCRIPTION-SPEC §3.3), and any other level off the host is refused. The host's piece between that node and the end then has no length; the grotesque renderer takes no weight from a straight piece of no length where a curve continues it (`grotesque._tangent_weights`). Only a band host that ends at such a junction inside the band's range can reach this: in the corpus that is the single-storey g's stem, whose `turn` hands it to the tail; every other band host (b, d, p, q, the a's) ends at a free terminal or a joint. A band end lying strictly between its neighbouring extreme and the level of the bowl's far extreme of the same kind (b's right side) is cut there from the ring the stem stands in for -- its quadrant runs on to an extreme level with that far side (`curves._level_extreme`), so it crosses at its own ring's angle -- and runs on straight along its own tangent to the host's axis, where the generated node is moved once every edge is final (`_seat_band_entries`), to where the last construction ran on: an end the frame insets leave uncut has no entry, whatever an earlier pass recorded. A node a straight edge passes through must then lie within the edge's own span: one that stands past an end, as a run-on landing beyond its stem's end once did, is refused (`through-node-outside-span`, `resolve._check_through_spans`), because neither the body-box check nor the frame check can see it -- the body box spans the descender, and the frame check's box grows by the glyph's own centrelines, so a skeleton that is itself wrong vouches for its ink. The run reaches the axis no farther than the far side's level: the nearer the band comes to that level, the nearer the end's tangent turns to the stem's direction, and a straight run would pass the level (from an inset of about 0.28 on the neutral grotesque), cross the other end's run and, nearer still, land past the bowl and the stem's own end. A ring does not: the ring the end is cut from runs on past the edge to its own extreme AT the far level. So an end whose straight run would pass the level follows its ring instead, for the share of the way to the ring's extreme that the straight run would lie past the level, and runs from there straight onto the axis where it crosses the level (`resolve._ring_shares`, `_ring_run_on`); the two ends then meet on the axis at one point. The share is nothing where the straight run first reaches the level, so the two constructions are one line there, and all of the way as the band reaches the level, where the end crossing the edge is the ring's extreme. A band whose two ends have both reached the far level, each from its own side (an inset of a half and above), has closed: both ends stand at that level on the stem's edge and the bowl is its whole ring, tangent to the edge, each end running square onto the axis inside the stem. An end aimed a stem width short of the bowl's own extreme (`resolve._aimed_inside`) remains for a bowl whose far level lies within a stem width of that extreme; no corpus bowl reaches it. One end beyond the level with the other short of it (the double-storey a's foot, whose bowl rises past its far side's level to the band) is the bowl's own extreme and stands on the axis at the band. The renderer's two counter blends of such a bowl meet rather than cross (§5, the band bowl's entry). At the band's top the population's one face there (face-72, geometric class, `b_bowl_entry_v_over_x_height` 0.5645) crosses its stem at 84 degrees: a ring standing on the stem, which is what the closed band draws. The population draws the first: a bowl crossing its stem a quarter of the x-height up at about 62 degrees, where a bowl leaving the stem's axis along it crossed at a tenth at 24 degrees and left a stub where the population leaves a spur.

**`meets:` is a sequence, keyed by `at:`.** A block is one END's statement, and an edge may meet a host at both of its own ends: g's `link` leaves the eye at its top and meets the loop at its foot. That gap was filed with `around:`'s predecessor, and the two land together. A mapping still means a one-element sequence — every corpus file but g's `link` writes one — so nothing else changed. Two blocks naming one `at:` is `meets-blocks-not-keyed`, and a band block, which places *both* ends by rule, may not share the list.

**A kind stays on the node and a seat stays on the member**, which is the distinction the amendment this section replaces got half right: *"a kind is one word for the whole meeting and this is a fact about one member"*. That cuts both ways. Fifty-odd of the corpus's junctions are degree 2 and have no member and no host — a `joint` where a bar turns into a diagonal is two strokes and neither abuts the other — so a kind that lived on the member would have nowhere to live at all. `junction:` is the meeting's word; `seat:`, `gap:` and the tangent statement are one member's.

**`through:` stays on the host, and it is not a second statement of the meeting.** `through: [{node: X}]` is the HOST's claim about its own centreline — *my path passes through this point* — which constrains the host's curve, fixes the order the splitter cuts in (declaration order is load-bearing) and sits in a list that also carries literal waypoints with no member at all. `meets: {at: X}` is the MEMBER's claim about its own end. Where they name the same node they are two facts about two different edges; neither implies the other, and a member may meet a host at the host's own endpoint with no `through:` entry anywhere.

#### The four seats

**`axis` — on the host's centreline at the node.** The default, and what `through:` + `junction:` said on its own before. A block is written with `seat: axis` only when it has something else to say (a tangent, a band).

**`rail` — on the host's offset boundary** (was `roots: {at:, from:}`, DESCRIPTION-SPEC). Right for a meeting the members *abut* rather than pass through: a diagonal that runs into the flank of a stem starts on the stem's rail, not on its axis, and §4's frame-limit inset cannot say so because the inset moves the node and the node carries every member with it. Three quantities, **none of them authored**:

* the declaring member's own end at `at:` is placed on `host:`'s offset boundary, **half of the host's own resolved weight** off the node (the weight law at the host's tangent there, times the host's taper profile), on the side the member's far end lies;
* that end then takes §4's frame inset **in its own right**, on each limit the node carries whose plane the lateral displacement runs *along* — a limit it runs *across* is the host's to answer, since the rail already stands where the host's ink does;
* the node keeps its declared kind, its degree and both of the member's endpoints, so §5.1's taxonomy, §5.3's continuity contract, the resolved `Junction`/`Terminal`/`Counter` shapes and every `identity.yaml` count are unchanged. One endpoint's *position* moves, through `end_overrides`.

**§6 stage 7's positional corollary is amended for it**: a junction member's own endpoint no longer always stands on `junction.position`. Adopted by `corpus/uppercase/M.yaml`'s two diagonals, whose left open counter closes at 0.784 of the cap where it closed at 0.656 (bound population 0.644–0.944).

**`along` — on the host member's own centreline, `gap:` stem widths from the node** (was `$junction.confluence: offset` plus `$junction.confluence_offset`, spec'd at M3 closure). The member does not converge at the node at all: it roots on `host:`'s centreline, `gap:` stem widths of arc from the meeting position, and runs straight from that root to its authored far endpoint. Its end is rewritten to a synthetic `branch` junction there, and the host is split at it, so the B1 invariant — every junction is at segment ends — survives.

The chain the genome policy used to *compute* — rank the attached members by the height of their far endpoints, root each on the previous — is *declared* now, one `host:` at a time. K's leg says it roots on K's arm; R's leg says it roots on R's bowl. **Reference anchor** (the reason the seat exists): measured k limb angles over the v1 fit set are 44.5–45.8° (arm) and 51.9–57.7° (leg) — a 56° leg reaching (1.0, 0) is geometrically impossible with every limb rooted on the stem, which is why rooting them all at one point plateaus at IoU ≈ 0.70 on k.

**`placed: root`** (2026-12-13) says the height the `at:` node states is where the member roots, not the node's own: the resolver seats the node in stage 5's fixed point so that the root, the gap along the straight host, stands at that height (DESCRIPTION-SPEC §3.3). K's and k's legs state it, because the rows their joint's freedom reads measure the knee, where the leg parts from the arm.

`gap:` defaults to the role-scoped `$junction.limb_gap`, so a genome keeps one-word control of every limb cluster at once — which is what the retired `$junction.confluence_offset` bought and what had to be bought back when the policy left the genome. Shipped values: 1.77 lowercase / 1.95 cap (`neutral-grotesque` and the two test families, and both drafts), 1.8 lowercase / 1.95 cap (`humanist`); `genomes/base.yaml` carries 3.0 as the floor nothing selects. A limb that leaves a bowl along its return names its own gap, `gap: $junction.bowl_limb_gap` (the R's leg, since 2026-12-13): its place is measured on its own row, `R_leg_root_gap_over_cap_stem` (where the leg's line roots from the stem's centreline, in capital stems; `tools/measure_junction_ink.py`, sixth amendment), to which `tools/generate_genomes.py` binds the cap-frame value at the genome's class column: the grotesque genomes stand on it (2.956, since 2026-12-14), and the humanist, the slab and the transitional draft, within one class sd, hold the 1.95 the shared gap gave them.

The old `point` policy has no `gap:` spelling — a zero gap still roots the limb on the host and splits it there. `point` is now what a corpus says by **not** writing `seat: along`: every member seats on the axis at the shared node. Y and y are that case and always were (the policy skipped a convergence with no through-stroke), so they carry no `meets:` block at all.

**`inside` — within a dot, at its middle** (2026-12-07; DESCRIPTION-SPEC §3.3). A `tittle` host only. The member's end stands halfway along the dot's line, `share:` of the dot's width wide (a `dof()`), displaced across the dot so its rail on the side it bulges toward runs on the dot's rail; its weight is the law's scaled to that width where it leaves (`resolve._inside_seat`, `_Glyph.seat_scales`, carried to the renderers as `Segment.seat`). Like `rail`, it moves one endpoint through `end_overrides` and leaves the node's kind, degree and position alone, and the node's frame inset is the host's. The renderers draw the dot whole at an end whose other members all leave it from inside (`grotesque.seated_inside`), draw no junction patch for such a member, and do not ease it onto the dot's width (`_tangent_weights`). Adopted by the comma's tail (and so the semicolon's): a round head is one disc the tail leaves at its lower right, a square head keeps the one corner at the baseline that 12 of 15 grotesque faces draw.

#### `around:` — where round a ring the member leaves it

The four seats above say how an end sits *at a node something else placed*. `around:` is the one key of the block that **places the node**:

```yaml
nodes:
  root: {junction: branch}                  # no at: -- the member states it
edges:
  bowl: {role: bowl, form: ring, through: [{node: root}]}
  tail:
    role: tail
    form: line
    from: root
    to: tail.end
    meets: {at: root, host: bowl, around: dof(Q@tail_joint_angle)}
```

The quantity is **degrees counter-clockwise from the host ring's own right extreme, measured in the host's normalised frame** — the box the ring is constructed in, mapped to the unit square, origin at its centre. The resolver places the node at the crossing of that ray with the host's constructed centreline.

**Why normalised.** §4's description frame is anisotropic and the description→font-unit map is affine *per axis*. Normalised box coordinates are invariant under exactly that class of map, so the declared angle is the same number in the description frame and in font units, on a 1000-upm face and on a 2048-upm one. A raw `atan2` about the box centre would make the declared angle a function of the genome's ink width — the defect `about: extent` was designed to avoid (§4/B2).

**Why it is acyclic where the host lists the node in its own `through:`.** A ring's centreline is a function of its box and its role's exponent and of nothing else (`curves.construct_ring` takes four numbers), so the angle is solved against a curve the node does not help determine. `resolve.py::_ring_sides` is the split that makes that readable before any geometry exists, and `derive.collect`'s `around` branch needs nothing.

**Uniqueness is asserted, not assumed.** A ray that meets the host's centreline more than once is `around-not-unique`, a `ResolveError` naming the edge. A nearest-crossing fallback would put back the tie-break `near:` was.

**What it replaced.** Six nodes read `at: on(<ring>, near: {h: …, v: …})` — a hint point projected onto the host — and the ten numbers in those hints were ten `seed` rows refused as *projection inputs*. A point on a ring is ONE degree of freedom; the hint spelled two, and the second was not geometry. `near:` **retired with them**: those six were the only hinted `on()` in the corpus, and `h: on(<edge>)` as a single-axis derivation keeps its nine sites unchanged.

#### The tangent statement

`tangent: true` says the member leaves `at:` along `host:`'s own tangent (was `springs: {by: tangent}`); `angle: $<role>.<param>` turns it that many degrees off the base — off `host:`'s tangent where `tangent:` is also set, off the direction the member's own form would otherwise take there (a cardinal extreme) where it is not (was `departs:`). One key pair, because the two were always one construct with two readings: they differ only in what the angle is measured from.

**Two refusals retired with the mechanisms.** `roots-at-a-confluence` and `springs-on-a-confluence` both said *"§5.1 hands this meeting to the renderer and the genome, so a corpus statement here takes back a delegation"* — a rule that only existed because there were two displacement mechanisms and one delegated kind. There is no delegation left. And `springs-and-departs` — "two mechanisms writing one tangent" — cannot be stated: there is one tangent statement per block, and a block is one member's end.

`resolver/resolve.py::_apply_meets` is the whole implementation, one pass with two seat branches, run inside §4's inset fixed point for the rail branch (a rail seat is measured off the host's *inset* centreline and carries its own limit inset, so its movement joins that loop's convergence test).

**Note.** The paragraph that stood here was the corner work's dated amendment introducing `roots: {at:, from:}` — *"No junction kind can say so, because a kind is one word for the whole meeting and this is a fact about one member; and §4's frame-limit inset cannot say so either, because the inset moves the node and the node carries every member with it."* The diagnosis was right and the later review took it further: the fix taken then was a new edge-level block *beside* `springs:` and `departs:`, where the whole meeting model belonged on the member. `roots:` is `meets: {seat: rail}` above, with the same three unauthored quantities and the same amendment to §6 stage 7.

### 5.2 Terminal taxonomy (closed enumeration)

| style | v0 status | meaning |
|-------|-----------|---------|
| `cut` | active | flat shear; see cut geometry below |
| `rounded` | active | semicircular cap |
| `pointed` | active | tapers to (near-)zero width |
| `ball` | reserved | ball terminal (didone class) |
| `teardrop` | active (2026-10) | a ball one `swell` across, centred on the end (a radius back from it at an aperture's mouth) and tangent to the outer rail, joined to the stroke by a straight neck; drawn where the description declares the end's `swell:` and it is wider than the stroke at the neck (one ball diameter back), else the end is the ordinary cut |
| `serif` | reserved | serif as attached component — later benchmark, never baked into descriptions |
| `flared` | reserved | flared/splayed terminal |

**The teardrop (2026-10).** A curved stroke's free end is as wide as the stroke behind it in every sans class, and swells to about a stem across at the top of `c`, the hooks of `a` and `f`, the arm of `r`, the tails of `y` and `j` and the matching ends of `2`, `3` and `5` in the serif class, where the stroke behind is about half a stem; the lower ends of `c` and `e` and the ends of `6` and `9` thin instead (the lower ends of `e` and `c` are cut at their class's reading since 2026-12-09, a class-indexed row each, the serif genomes holding their subclass's median through `correction: genome`; `tools/measure_terminal_swell.py`, fourteen rows `<glyph>_<site>_terminal_swell_over_lc_stem`: the diameter of the largest disc the end holds within one stem of it). The description states WHERE a terminal has a swell (`finish: {swell: dof(c@upper_swell)}`, DESCRIPTION-SPEC §3.5) and the ledger its size; the genome's terminal STYLE says how it is drawn. A renderer draws `teardrop` in two parts (`grotesque._set_swell`, `grotesque._ball_disc`): over its last ball diameter the stroke SWELLS along its own curve -- the rail on the curve's convex side holds the neck's half-weight, the inner rail blends from its own width toward the ball's, bounded by the tightest radius of curvature on the way so it never folds back on a tight curl (the r's arm) -- and closes round; and a DISC the measured swell across, tangent to the outer rail at the end, hangs on the curve's inside as the population's balls do and is centred on the end, reaching one radius past where a cut would be. A ball that closes an aperture's mouth (the a's hook) stands a radius back along the stroke instead, so its far side reaches the node the mouth's ink row places (rule, 2026-12-08: centred on it, the slab's a's ball bottomed 0.082 x-height under its aperture floor; `grotesque.MOUTH_BALL_SET_BACK`). Both join the ink after the body clamp, as a serif's slab does, and the end takes no cut trim. Two earlier forms were retired on their specimen pictures: a ball flush with the cut sat small inside the stroke, and a convex hull of disc and stroke met a curved stroke with a straight neck at an angle. The resolver still places the end exactly as a cut. An end whose swell is not wider than its stroke AT THE NECK -- one ball diameter back, behind the last half stem that every curved end, built at its bowl's extreme, curls into and the contrast law makes heavy -- is drawn as the cut, keeping every device a cut end carries (the n's foot keeps its slab), and the serif device puts no slab on a teardrop. The monoline proof draws the cut.

**A cut end's swell (2026-12-03).** An end that declares a swell and draws no ball is cut at the swell's width, whatever its style (`grotesque._set_cut_swell`), unless it is one of two kinds (`grotesque.cut_swell_drawn`). An end that runs straight and level into its cut, turning less than 15 degrees over its last lowercase stem, keeps its stroke's width: widened on its inner rail alone, a straight run reads as a sag toward the cut rather than a terminal's weight (the f's hook and the j's tail turn 0.0-11.6 degrees there on the shipped styles; every other swelled end turns 19.3, the r's arm, to 78.6). And an end of the `tail` role keeps its stroke's width: on the population's short tails the swell and the tail's bottom read the same place, so a swell drawn at the cut moves the bottom, which the tail law places at the round's weight (with it, the j's bottom over its stem went from -0.97 to +1.14 of its class's sd on `neutral-grotesque`, and `demo-contrast`'s j and y from 0.99 and 1.03 of their own o's bottom to 1.46 and 1.62). Those ends' swells are queued. Elsewhere -- the a's hook, the r's arm, the top of c, the upper ends of 2 and 3, the lower ends of 3 and 5 -- the inner rail eases from its own line to the swell over the stroke's last 3.9 lowercase stems, or the whole stroke where it is shorter (on a `bowl` stroke, over the stroke past the bowl's last horizontal extreme alone, running from its width there to the swell: rule 2026-12-09, `grotesque._bowl_extreme`), on the quintic smootherstep along the rail's own arc length: it leaves its line with continuous curvature and runs into the cut the same way, with no stretch of its own before it (along the centreline's length instead, the rail takes a corner wherever the centreline's curvature steps: 2.9 degrees on `demo-contrast`'s j). The stroke grows where it is thinner than its row (the a's hook and the r's arm read 0.83 and 0.89 stems on `neutral-grotesque` against their class's 0.955 and 0.952) and thins where the contrast law makes a bowl's last stretch heavier (the upper ends of 2 and 3, the lower ends of 3 and 5, 1.04-1.07 against 0.97-1.01). Both the run and the share are read on the population's outlines (exploratory, not ledger rows): the width normal to the outer edge, fitted from the cut by the stroke's own width plus a departure that eases out on the same curve, runs 3.9 stems at the grotesque class's hook ends (IQR 2.9-6.0, n 104) and reaches the 6-stem window everywhere else, so the departure belongs to the free stroke; the inner edge carries 0.97 of it at a, c, f, 2, 3 and 5 (sans median, IQR 0.66-1.27, n 231) and 0.73 at the r's arm and the j's and y's tails (IQR 0.12-1.12, n 108). The renderer puts all of it on the inner rail: nothing in a resolved glyph tells the r's arm from the hooks by its share, and an outer rail that moved would move what the rows placed by it (the r's arm's end heading). So the outer rail keeps its own line, as a teardrop's does, the cut stays on its plane through the node, and no ink extreme moves. Every swell the renderer draws reads within 0.91 of its class sd on `neutral-grotesque`, `humanist` and `demo-contrast` (`tests/test_hook_weight.py` holds them to two).

**Cut geometry**: a cut terminal is sheared along a plane that the **corpus states** where the plane is structure and the genome chooses where it is style.

**The plane is authorable, and the chain below is its DEFAULT.** A free end may say its own plane, in its glyph's `terminals:` block:

```yaml
terminals:
  arm.end: {finish: {plane: on(cap_height)}}   # this face lies ON the cap line
  leg.end: {finish: {plane: on(baseline)}}
```

The vocabulary is closed at four, and is a re-spelling of the three planes this section already resolves to: `auto` (the chain below), `on(<metric line>)` (→ `horizontal`), `vertical` (the body edge, which has no metric name) and `cross-stroke` (→ `perpendicular`). A horizontal plane in this corpus is always some metric line's, so `horizontal` is refused by name and the line is named instead — which lets the loader check the claim against the node's own `v:` placement. `perpendicular` is likewise refused in the corpus and stays the resolved word and the genome's word.

**An authored plane is a claim that the plane is STRUCTURE**, so it is authored only where the population says so — today the 24 corner rows of `tools/measure_corner_orientation.py`, horizontal on all 72 faces of the bound population (23 authored entries; `w`'s second corner is its mirror's image and `W` derives from `w` whole). Everywhere else the plane is style, `auto` stays, and `$terminal.angle` remains the dial.

**Two conditions of the chain therefore change their job.** The fit test (`_face_fits`) **reports** and no longer chooses: an authored plane whose face is wider than the body box is drawn as authored and raises `authored-plane-overflows`, because a structural claim is not something a box test overrules silently. The lateral overflow inset stays and applies to an authored plane exactly as it applied to a chosen one — it is what closed the K sliver. The 30° condition stays a **floor**, and is the one condition that still chooses: below it `_ink_extent` does not use the cut-face formula at all, so the inset cannot absorb the overflow and the body-box check must then reject ink the description asked for; the end falls back to the chain and says so (`authored-plane-near-parallel`). Measured over the six genomes at the 24 authored ends: the fit test declines **none** of them, and the floor fires at exactly one — K's arm under the two draft serif genomes, where the arm leaves its knee at 28.2°. F7 is empty over all twelve builds. *Amended 2026-12-07 — an end on a metric line is cut on that line at any angle.* The 30° floor no longer binds an end authored `on(<line>)`: the claim says where the end stands, and a dial that lays its stroke down (the x-height's lowest offered setting lays the k's arm down to 22.5° on `serif-slab` as it was drawn; a width of 1.3 the K's) does not move the end off its line. Under the floor the k's arm at x-height 420 fell back to the chain, was cut on the body box's right edge with its node 39 units under the x-height, and the serif renderer slabbed it upright; on every shipped style the k's arm went the same way at the x-height's bottom and the K's arm at width 1.3 (`tests/test_dial_sweep.py`). `_ink_extent` measures any plane that cuts its stroke (`_MIN_LINE_CUT_SINE`, 0.05, the cut construction's own arithmetic limit, which only a stroke lying along its own line reaches), and a horizontal cut's overhang is the face's own, unclamped (`geom.cut_overhang`). The floor still binds a plane the chain chooses and a genome's fixed cardinal. At every genome's own settings no authored end falls under 30°, and F7 is empty over the sixteen builds.

And where an authored plane meets a genome that names a plane for that stroke's role, `validate` reports `terminal-policy-over-structure` (report-only, and a lint column): the corpus wins, and a genome whose family rule has been overruled is visible instead of silent. It reads **zero** on all four shipped genomes — `humanist`'s face-level `perpendicular` is overridden back to `auto` for `arm` and `leg` by `terminal_roles` (below), which is what closes item 3.

Where the plane is `auto` — every free end in the corpus but those 24 — its orientation is `$terminal.shear_reference`:

- `perpendicular` — perpendicular to the stroke direction at the end;
- `horizontal` / `vertical` — a cardinal cut regardless of stroke direction, except on a stroke running within 30° of that plane (M's stems under `vertical`, an underscore under `horizontal`), where the plane meets the rails nowhere near the end and the face is unbounded: that end takes rule 2 below, the cardinal nearer square to it, as `auto`'s limit plane does under the same floor, and the resolver says so (`shear-reference-near-parallel`, naming the role's dial). A fallback and not a refusal, because the dial states how a role's ends are cut where they can be cut so, and refusing every stem of a style that cuts its curves vertically would make the setting unusable;
- `auto` (grotesque default) — **the frame-limit rule first, then the perpendicular rule**:
  1. a cut terminal **declared on exactly one** frame limit is cut on *that limit's own plane* — horizontal on the baseline / x-line / cap / ascender / descender, vertical on a body-box edge. Three conditions fall through to rule 2: a plane running within 30° of the stroke itself (the face would be unbounded); a node on **two** limits (a corner has no single limit plane); and a plane whose resulting **face would not fit inside the body box** — a cardinal cut on a diagonal makes a face of half-extent `(w/2)/|sin(plane, stroke)|`, and DESCRIPTION-SPEC §2 (M2 ruling B) forbids nominal ink outside the box, so the rule may not create ink the validator then has to reject.
     **An end standing a stated inset inside a limit is on that limit for this rule.** A node placed by `ink_inset(<left|right>, …)` (DESCRIPTION-SPEC §2) counts the named body-box edge among its limits when its plane is chosen (`_plane_limits`), and is cut on that edge's plane exactly as an end standing on the edge is, under the same three conditions. The inset says where the ink stops short of the limit, not that the stroke has turned away from it. **The plane is decided once, on the limit, and held** (`_decide_inset_planes`): after stage 5's first inset loop, with every other node inset, the end is stood on its limit and inset there as an end authored on it is, the chain deciding as it does for that end, and `glyph.held_planes` keeps the cardinal it settles on through the ink passes and the aperture lever. The end's first guess is then where it stood, moved in by the reach. The ink claim places the end by its face, and the face is the plane's, so a plane re-decided at every pass and the claim moved each other and an end could settle under either cardinal depending on where the solve began (the s's upper terminal under a vertical cut 14 units in from the right limit, or a horizontal one 61 units in). Decided on the limit, each end keeps the plane it had there: on the shipped builds and across the playground's dials, no plane differs from the one the same end had standing on the limit. The lateral overflow inset does not apply to such an end: its claim already stands the face's corner at the reach.
  2. otherwise, whichever cardinal plane is nearer the perpendicular.

  Rule 2 alone reproduces most of the class — n's vertical stem foot cuts horizontal; s/c/e's near-horizontal terminal strokes cut **vertical**, as the grotesque references do, where a perpendicular-only rule would bevel s at ~45° — but it fails wherever a *shallow diagonal* ends on a *horizontal* limit, and it fails by producing a sliver instead of a face. Measured: K's arm leaves its knee at 32.5° and every face in the v1 fit set cuts it flat on the cap line, ink spanning h 0.749–0.976 of the glyph's ink width at v 0.995; rule 2 picks vertical there and our tip comes to a 0.01-wide sliver. **On the shipped corpus the fit condition currently declines K's arm** — at its authored h 0.95 the horizontal face would reach x = 605 on a 560-unit body — so K keeps the vertical cut and the sliver. Closing that needs the arm's node at h ≤ 0.85, which costs 0.078 of soft IoU (0.805 → 0.727), so the corpus keeps h 0.95 and the sliver is a recorded open item, not a silent one. Rule 1 is stated about the limit, not the character: it changes exactly that one class of terminal, leaves E's and F's arms (which end on the body's *right* edge, a vertical limit) cutting vertical as before, and agrees with rule 2 everywhere the two both apply — v w x y A V W X Y's tips on the cap and x-lines, every stem foot, z and Z's ends on the body edges.

  **Measured 2026-09-06 (the corner-orientation probe, `tools/measure_corner_orientation.py`; record `docs/research/EVALUATION-POPULATION.md` §4.4).** The corner case above — a node on **two** limits, which this rule hands to rule 2 — is now a measured quantity: 24 rows `<glyph>_<terminal>_cut_plane_deg` over the 72-face population, one per diagonal terminal the corpus authors on a corner (K's and k's arm and leg, x's and X's four, v/V/w/W/y/Y's tops). **Every face draws every one of them horizontal**: 1,716 readings, the largest 20.3°, no vertical, no perpendicular. The shipped grotesque resolves K's arm vertical and reads **89.87°** there; the draft serif genome resolves K's arm, k's arm and x's four vertical (the same nodes at a different weight fail the fit condition differently). The tie-break is therefore contradicted by the population at the corner, and the sliver recorded as an open item above is one of seven such terminals. The rule is unchanged by this note; the corner rule it calls for is the open item in EVALUATION-POPULATION §4.4.

  **The corner rule and the lateral overflow inset.** Two changes to `auto`, both in `resolver/resolve.py`. (i) *The corner rule*: a node on exactly two limits, one a metric line and one a body-box edge, takes the **metric line's** plane — a metric line is one the design draws against, the body box is where the advance ends — under rule 1's own two conditions (the plane at least 30° from the stroke, so horizontal strokes ending in a corner keep their vertical cut; the face fits, which with an h limit it always does because the node is inset by the face's half-width). The sentence above that hands a two-limit node to rule 2 is superseded. (ii) *The lateral overflow inset*: the fit condition no longer declines a metric-line plane whose face would cross a body edge — the node is brought inboard by the overflow until the face's corner lands on the edge, as a node authored on the edge already is, so the K sliver recorded above is closed without moving a literal (arm.end resolves to h 0.876 from the authored 0.95). Scoped to the face's reach *beyond the stroke's body*; a body that overhangs its box stays the validator's. Measured before landing: every population gate unchanged, K in all ten shipped builds and R in eight, the fit set's R cost paid as recorded twice before.

  **The chain's INPUT is the declared limit set.** "Authored on one limit" and "authored on two" were once counted off a float coincidence: `_anchor_of` asked whether each resolved coordinate was exactly 0.0 or 1.0 in frame units. They are now counted off the **declaration** — a coordinate in the ink domain naming a limit is on that limit, a coordinate in `axis(...)` is on none — so corner-hood is a property of the description and is stable under every genome. No rule of the chain changed and no charstring moved (F7 empty over all twelve builds); what changed is what the chain is told. §13's k cliff is the finding this closes, and its entry there records the sweep.

`$terminal.angle` is the additional deviation from the resolved reference plane (0 = grotesque; ~14° oblique = humanist). *Amended 2026-12-07 — the tilt is held off the stroke.* A tilt turns a cardinal plane toward its stroke only until the plane stands 45° from it, the nearest `auto` ever chooses, and a plane already nearer (an end cut on its line at any angle) is not turned toward the stroke at all (`resolve._held_tilt`, `_MIN_TILTED_CUT_DEG`). At +30 the K's and k's arms had come within 8° of their stroke, and their ends were pulled back onto the junction. No end at any genome's own settings tilts a cardinal cut.

> **Measured 2026-09-07 (the terminal-cut probe,
> `tools/measure_terminal_cut.py`).**
> The parenthesis's second half is a claim about the humanist *class*, and the
> population does not carry it. Twelve rows `<key>_cut_tilt_deg` read this
> quantity out of the ink at the CARDINAL terminals — a stem's foot and head,
> a bar's free end — over the same 72-face population: the humanist class
> cuts every one of them **square**, 153 of its 156 readings inside 5°, every
> class mean inside ±0.54°, on top of the corner probe's 24 diagonal
> terminals read horizontal on all 13 of those faces. `~14° oblique` is a
> doc-sketch value (DESCRIPTION-SPEC §9) that no measurement supports at any
> terminal yet measured, and `genomes/shipped/humanist.yaml` sets it against
> `shear_reference: perpendicular` for its whole face. The dial's *definition*
> above is unchanged and correct — it is what the probe measures. The
> aperture terminals (s, e, c) are still unobserved, which is what
> `corpus/params.yaml` already says of this parameter. The genome decision is
> HUMANIST-CUT §5, **decided the same day, and
> the amendment below is what it decided**; nothing here depends on it.

**Amended 2026-09-07 — the terminal trio is scoped by STROKE ROLE (`terminal_roles:`; decision, HUMANIST-CUT §6 and the landed section under it).** The three parameters above are still one block per face, and a genome may now overlay that block **per anatomy role**, so a family can cut its stem feet square and its aperture terminals oblique:

```yaml
roles:
  terminal: {style: sheared, shear_reference: perpendicular, angle: 14}  # the fallback
terminal_roles:            # per STROKE ROLE, overlaying `roles.terminal`
  stem: {shear_reference: auto, angle: 0}
  bowl: {shear_reference: perpendicular, angle: 14}
```

`terminal_roles:` is a top-level genome key, a sibling of `cap_roles:` and the same move one axis over: **`cap_roles` scopes a role block by FRAME (cap vs. lowercase), this scopes the terminal block by the role of the stroke a terminal ends.** The two compose — a cap glyph's face-level block is its `cap_roles` one, and the role overlay applies on top. Its keys are the 13 anatomy roles of DESCRIPTION-SPEC §3.2 (closed by the genome loader) and its values the `terminal` block's own registry parameters (closed by the registry at resolve time), so `corpus/params.yaml` remains the only place a parameter name lives. A role the overlay does not name takes `roles.terminal` unchanged, and a genome that declares no overlay resolves exactly what it resolved before — measured: every charstring of the other three shipped genomes × {monoline, grotesque} is byte-identical across this change. (2026-09-08: was the other four, of five; `reference-fit` retired by owner decision, owner decision.)

**Amended 2026-12-05 — the role overlay is scoped by frame as well (`cap_terminal_roles:`).** `cap_terminal_roles:` is `terminal_roles:` for cap-frame glyphs only, laid over it as `cap_roles:` is laid over `roles:`: same keys, same values, read by the frame a glyph is DRAWN in (a terminal is ink, the presentation stage), so the S and the dollar sign, which draw the s's spine in the cap frame, read it and the s does not. It exists because the spine role is drawn in both frames and the two are cut differently: the grotesque styles cut the lowercase s's ends square to the stroke (`terminal_roles.spine`, a style choice of the neutral grotesque's source: under `auto` the ends took the limit's upright plane and the cut face read 1.50 and 1.59 of the stroke's width) and keep the S's and the dollar sign's on the horizontal plane their class draws (`cap_terminal_roles.spine: {shear_reference: auto, angle: 0}`; `S_upper_cut_plane_deg` grotesque 10.3, sd 15.1). A genome that declares neither resolves exactly what it did.

The resolver reads the trio **once per terminal**, scoped by `piece.segment.role`, through the same `bridge.terminal_policy` accessor (`_assemble_terminals`, `_contributions`, and the body-box check, which has to measure the face the resolver actually draws). The `terminal-shear` bridge list is unchanged: the same three names cross, and a scope is not a parameter, so DESCRIPTION-SPEC's crossing stays countable and the obligation to "read the trio together" stays satisfied. The scope is the anatomy role and never a glyph, so the resolver stays character-blind (§13.0.2, F9).

**What landed with it.** `genomes/shipped/humanist.yaml` states all 13 roles: `auto` + `angle: 0` at the seven the population measured square (`stem`, `crossbar`, `tittle`, `arm`, `leg`, `spur`, `shoulder` — 137 of that build's 180 terminals) and the family's 14° oblique at the six that end a curve (`bowl`, `spine`, `tail`, `ear`, and the two that carry no terminal at all). The rejected alternative — putting `terminal_style` / `terminal_shear_reference` / `terminal_angle` inside each anatomy role's own registry block — would duplicate the enum thirteen times and split the trio B3 gathered.

**Ink extent at terminals**: for `cut`, the cut plane passes through the node position (ink ends exactly there); `rounded` extends past the node by half the local weight; `pointed` tapers to zero over 1.5 local weights beyond the node (fixed v0 constant, promoted to a registry param only if a second style axis needs it).

**Joinery obeys the frame too.** Nominal ink stays inside the body box by construction — the corpus validator refuses a description that puts it outside and the resolver insets every frame-touching centerline — but a *join* is not nominal ink. Two rules make the §7.3 obligation hold for joinery as well:

- a **miter** whose point would leave the frame is truncated on the limit it runs into, when that limit lies within the reach the miter limit already allows the join; the join then presents the flat face the limit makes, which is what the references draw. Measured: at 0.99 of the cap the reference M's upper-left ink spans h 0.000–0.185 to 0.000–0.212 across the v1 fit set — a square corner reaching ink-left at the cap line — where a bevel put ours at h 0.080–0.137 with its highest point 18 units below the cap (M 0.7767 → 0.7826, z 0.8841 → 0.9100). The reach bound matters: without it the digit 3's waist, a corner 196 units in from ink-left whose bisector happens to point at the left body edge, grows a flat face the whole way there (3: 0.800 → 0.732).
- whatever still escapes the **body box** — the two *vertical* limits only, since round overshoot legitimately exceeds the horizontal ones — is trimmed off the finished outline (`grotesque._clamp_to_body`). Measured on the digit four, whose crossbar/diagonal corner is authored at ink-left: its miter ran 36 units outside the body box.

**Cardinal cuts on frame limits** (M3-closure canonization; test-pinned): a diagonal terminal authored on a frame limit whose resolved cut plane is the cardinal parallel to that limit has its centerline retracted along the stroke so the cut face lands exactly on the limit — k's leg at (1.0, 0) ends its ink at the body edge, not a half-weight past it. (The body-box validator does not yet honor this retraction and false-flags k's leg; recorded implementation bug.)

"Reserved" = the enum value parses and validates but v0 renderers raise `UnsupportedTerminal`. Descriptions rarely fix the terminal style; the default is `$terminal.style`, so the same corpus renders grotesque or humanist without edits.

### 5.3 Continuity contract

- **Within** `arc`, `s_curve` and `loop` forms the centerline is G2-continuous, including across the sub-segments produced by splitting. A span whose two end tangents both lie within a degree of its chord is straight, and is built straight: legs a third of the chord along its tangents, no curvature solved for (`curves._runs_straight`). Its tangent lines all but coincide, so the corner read off them, and the curvature solve after it, set one leg anywhere from the whole span to nothing and folded the span back on itself.
- **Within an `arch`**: G2 through the crown; **G1 only at the blend** into the straight descent (M1 finding: G2 at the blend forces zero curvature there, and a single cubic then caps crown curvature at ~(2/3)·h/w² — about a quarter of what n's arch needs; the constraint is geometric, not an implementation choice). Decision: G1-at-blend is the v0 contract. **Decision 28, resolved 2026-09-28 — the arch is two quadrants, and they are two dials.** The M1 finding had read as a crown-curvature question, and the designated refinement was a two-cubic curvature-ramp descent; it was tried twice (2026-09-27) and reverted, because each run built through its quadrant's superellipse 45° point made the entry angle inert. The population's ridge, read at seven columns across the arch (`tools/measure_shoulder_notch.py`), says what was actually wrong: the lowercase arch **rises** from its stem in a large quadrant rounder than an ellipse (`n_arch_spring_exponent` 1.86 grotesque, 1.71 humanist, 1.56 serif) centred low on the stem's axis (`n_arch_spring_over_x_height` 0.566 / 0.609 / 0.642), and **lands** on the far stem through a small near-elliptical quadrant whose curve becomes the straight run near 0.72 — the height the one-quadrant construction had put the *springing* at. The u is the n's mirror (`u_arch_spring_over_x_height` 0.581); the cap U is symmetric, both ends springings, centred at 0.715 of the cap height with the o's ring exponent (2.24). So `construct_arch` takes a springing exponent (`$shoulder.squareness`, `(n - 2) / 4`, negative below an ellipse) and a far-quadrant blend height (`$shoulder.descent`, a via-opposite distance like `$shoulder.spring`), the chain builder takes a control-leg factor per piece, and an arch between two springings keeps the springing quadrant at both ends. `$shoulder.spring` and `$shoulder.squareness` read their rows directly, as `$bowl.squareness` reads the o's ring exponent; `$shoulder.descent` is solved per genome against the ridge a fifth from the far stem; `$shoulder.entry_angle` reads zero, the fitted quadrant's own axis crossing, with the ridge a fifth across as its check. The 2026-09-27 solve of the entry angle to 51° had reached that row by straightening the springing run into a diagonal with the crown's whole turn in one cubic — a curvature spike four times the 18° value on the n and sixteen times on the U, which read as a V — and both tier gates rose while it did; the gates measure agreement with a population-mean map, and a shape the eye rejects sat inside its band. *Amended 2026-12-03 -- the crown's column.* The decision put the crown at the horizontal midpoint and solved both quadrants together for one crown curvature. On the stated legs the two quadrants cannot share one (on the neutral grotesque's n, crown radii of 117 and 652 units: a tall springing quadrant and a short far one on one horizontal semi-axis), so the joint solve bent the springing quadrant off its superellipse (its leg pair 57 / 139 against the natural 95 / 86; the ridge a fifth across 0.894 against the grotesque class's 0.855, sd 0.011) and still left the crown G1 (radii 221 / 417). The crown's column, read with the column free on the extreme of the arch's vertical runs' midpoints (`tools/measure_arch_crown.py`, an instrument that recovers a build's stated column within 0.015), is 0.569 of the gap between the stems (grotesque, sd 0.023) and 0.596 (humanist, sd 0.061): not the midpoint. So an arch whose far end is not a springing crowns at `$shoulder.crown`, bound to `n_arch_crown_column_over_gap`; its springing quadrant keeps its stated legs, and the far quadrant meets it G2 by solving its own crown leg with its blend leg natural (the blend is G1 by contract). The cap U, an arch between two springings, keeps the midpoint and the joint solve. On the neutral grotesque the ridge across the arch reads 0.857 / 0.902 / 0.930 / 0.944 / 0.951 / 0.944 / 0.923 at the 0.2-0.8 columns against the class's 0.855 / 0.903 / 0.929 / 0.941 / 0.947 / 0.942 / 0.923, and the crown is G2 at every setting of stem weight, width scale, x-height, shoulder squareness, springing and entry angle swept on the five grotesque-renderer builds.
- At a `tangent` junction the two centerlines are G1-continuous.
- At a `branch` the join is **G0 only**: the springing segment's start tangent differs from the through-stroke tangent by the resolved `$shoulder.entry_angle` (measured per §6 stage 5). **The renderer owns the fillet**, and draws it at the style's inside-corner radius: its class's measured value, which is 0 -- a sharp corner -- in every class (`tools/measure_crotch_radius.py`; decision 2026-12-13), unless the genome states one as `renderer_params.<renderer>.fillet`, in stems, its depth capped at the right-angle cut of the radius stated. There is no G1 guarantee at branches — an earlier draft claimed one, which contradicted the nonzero entry angle. The renderer also owns the member's *seat* on its host: where the member arrives nearly along the host (six's and nine's arc on their loop), the population's outer edge is one curve through the node, which a stroking renderer gets by ending the member on the host's cross-section and taking the junction taper from the rail that faces the host's ink (`grotesque._seat_on_host`, `grotesque._relief_sides`, 2026-09-24).
- `corner`, `tee`, `cross`, `apex`, `vertex` are G0; the meeting angles are whatever the member tangents say.

## 6. Resolver semantics

`resolve(corpus: Corpus, genome: Genome, seed: int = 0) -> dict[str, ResolvedGlyph]`

A pure function. Stages, in order:

1. **Load + validate** corpus and genome. The loader is strict: unknown keys AND duplicate keys are errors. Validation includes graph well-formedness (edge endpoints exist, node degree matches junction/terminal typing), the identity table (`corpus/identity.yaml`: counter counts by type, role multiset — duplicates significant — terminal count, inflection count; DESCRIPTION-SPEC §7), the structural-line budget (DESCRIPTION-SPEC §10.6), and alternate-conflict constraints against the genome's alternate selections (strong violation = error, weak = warning).
2. **Alternate selection.** For each character, the alternate named by `genome.alternates[<name>]`, else its `default`. From here on the glyph is just "n", "a", "g" (one genome = one font; no GSUB in v0).
3. **Parameter environment.** `genomes/base.yaml` overlaid by `genome.roles`. Unknown parameter names in a genome are errors — `corpus/params.yaml` is still the closed set of NAMES, and only that. The base genome states a value for every name the registry declares, and one it does not state is a load error rather than a resolved default: the fallback did not move to a new home, it retired.
4. **Placement resolution.** Every `h`/`v` value becomes font units: plain numbers scale by body width / frame height; `$role.param` refs pull from the environment; symbolic vertical refs come from `genome.metrics`. **Spring frame rule**: `$shoulder.spring` is defined as a distance measured **from the frame extreme opposite the arch's `via`**, along the through-stroke. When referenced as a `v` coordinate it resolves to `v = spring` for `via: up` and `v = 1 − spring` for `via: down` (only vertical `via` arches exist in v0). One value therefore styles n m h r *and* u.

   **A reflected freedom folds here, and only here**. A `dof(<feature>)` that a `symmetry:` or a `construction:` took the image of carries the axis centres it was reflected about (`Tunable.reflected`, written by `schema/expand.reflect_settable`); this stage adds the genome's delta to the neutral and then folds `2c − v` once per centre (`placement_constructs.reflected_value`). The generators do no arithmetic — they could not, since δ does not exist at load, which is exactly why a settable coordinate had **no image** under a reflection before. The image is the same freedom, not a second dial: one genome move takes both readings and they stay mirror images to the unit. `about: extent` is unaffected — it remains this frame-centred reflection plus the rigid translation stage 4.5 applies (`resolve._turn_about_extent`).
5. **Centerline construction** per edge form (resolver/curves.py). All constructors apply the half-nominal-weight inset at frame extremes (§4) using the normative weight law (§7.1):
   - `line`: trivial.
   - `arc`: one G2 run, no inflection, bulging per `via`/`through`, constructed as a **chain of superellipse quadrants** between consecutive constraint points (exponent `2 + 4 × squareness` from the role table, §7.2); an endpoint that is not itself at a curve extreme **truncates its quadrant toward a virtual extreme** beyond the endpoint (M1-canonized — reproduces the authored e and a bowls to 0.001; ledger 5).  An end declared `tangent: onward` is that truncation where the end IS the arc's limit (t's tail, which ends at the glyph's right cut square while still rising): the quadrant beyond keeps the proportions of the one before it, so the end arrives along the curve and the run keeps no inflection; with no quadrant to continue the end stays the extreme. An end whose direction is stated (`tangent:`) is cut there and is no extreme of the arc: the arc's other end reads its limit without it (`curves.construct_arc`), so the e's `long_tail`, whose tail stands on the right limit beside the bar's right end, keeps that end the ring's side and its tangent upright. An arc that leaves a ring along the ring's tangent takes the ring's sides as its limits (`resolve._ring_reach`): a free end short of them is cut from a quadrant reaching them, not an extreme of its own.  One that carries a side of the glyph on past its ring (the six's left side, the nine's right) turns from that side's own extreme, a waypoint at the measured height, and leaves the ring at or before the ring's side, never past it (DESCRIPTION-SPEC §3.2). Two coordinates within 1e-6 units, the precision the resolver publishes a centreline at, are one coordinate to the construction (rule, 2026-12-11; `curves._LEVEL_TOL`): a waypoint that close to level with its arc's end leaves it along a level run, and an end whose travel is that close to level arrives level. Two anchors stated on one line are inset each by its own reading of the weight law and agree only to the arithmetic's noise, which a stated stress (§7.1) makes nonzero: at 1e-9 the D's heel read its run's end as a vertical extreme and the bowl arrived at it upright.
   - `arch`: springs from `from` at `$shoulder.entry_angle` — **measured from the through-stroke's tangent at the branch, rotated TOWARD the arch's `via` extreme, in font-unit space** (M1-canonized; the only reading that draws an n, and the one under which 18° is the closed grotesque arch and 32° the open humanist one — an earlier "away from" wording was wrong; / ledger 2). Geometry (v0 normative; ledger 3): the **crown apex sits at the horizontal midpoint** between the springing stroke's centerline and the descent's centerline, at the `via` frame extreme (inset per §4); the curve blends into the straight descent at **the springing node's height** on the descent side, entering `to` parallel to the nearest stem axis — so a zero entry angle yields a symmetric arch, and m's second arch may branch at exactly `$shoulder.spring` on the first arch's descent. The blend point is computed, never stored. The arch takes **no squareness** (its crown is the constructor's own curve; `$bowl.squareness` does not reach arches — ledger 7). A `through` node on an arch is an **attachment point only**: it must lie on the post-blend straight run (validation error if the computed blend point falls beyond it — ), and its authored position is projected onto the constructed run, warning past 0.08 frame-span error, mirroring the loop rule (ledger 18).
   - `s_curve`: exactly one inflection; `through` waypoints with optional tangents; tension from the role→parameter table (spine → `spine.tension`; the spine is the only s_curve role since M2). Tangent assignment (M1-canonized; ledger 6): an authored `tangent` always wins; a waypoint on a frame limit gets the axis-aligned tangent of that limit; any other waypoint gets a Catmull-Rom tangent from its neighbors; chain-end tangents come from circular-arc reflection of the adjacent chord. `tension` is the cubic control-leg length as a fraction of its chord, with 0.5523 reproducing a circular arc. The inflection's tangent (`$spine.slope`) is a direction of the CENTRELINE and is read off the population's thinned ink where the spine crosses its middle (`s_spine_centreline_angle_deg`), not off the middles of its horizontal ink runs: the chain holds zero curvature at an inflection, which puts the side's control point on the inflection's tangent line, so a tangent steeper than the population's shortens that leg to nothing and turns the bowl in a corner into a straight spine (2026-11-23). Validation (added after M1 defect 1): every authored interior tangent must lie within the cone of its two adjacent chord directions, ±2° tolerance — a tangent steeper than both chords forces spurious inflections and is a corpus/genome error.
   - `loop`: closed G2 superellipse cycle kissing the four `box` extremes (inset per §4). A `through` node on a loop is **projected onto the constructed curve**; its declared position is an ordering/locating hint only, and validation warns when the declared-to-projected distance exceeds 0.08 of the frame span.
6. **Aperture adjustment** (resolver/aperture.py) — runs on whole edges, BEFORE splitting (M1-canonized order; ledger 17). Applies **only** to counters of `type: aperture` (never `open`). Full semantics in DESCRIPTION-SPEC §5.1: centerline throat with the two-case exclusion rule, openness as a multiplier on the authored neutral throat, edge re-solve with iteration cap and convergence tolerance, and clamp-bind behavior (frame containment wins; warning + best effort). The mouth terminal moves only the way that takes the throat toward the target -- back along its stroke to open the mouth, on past its end to close it -- and never past a turn in the throat, beyond which moving on reverses the effect by cutting the letter away (`aperture.solve_displacement`). **A terminal standing on a frame limit moves along that limit, not along its stroke** (`_move_along_limit`): the s's, S's and dollar sign's terminals stand on the body box's left and right, and the lever moves each up or down its edge, inset at every trial as stage 5 insets it, so the letter's extents stay where they are and the halves' offset stays in its class band across the slider (`tests/test_spine_lean.py`; retracted along their strokes, the s's terminals each came inboard of the opposite bowl's extreme and the neutral grotesque's s read -0.15 of its ink width at 1.1). **The lever moves a stroke's end; it does not re-decide how the end is cut**: stage 5's §5.2 chain chose the end's cut plane from where the end stood and placed it by that plane, and the plane is held while the lever moves it (`_end_plane`, `glyph.held_planes`); re-decided at each trial it flipped between a vertical cut on the edge and a horizontal one a face's half-width inboard, and drew a face outside the body box or a terminal a tenth of the width in. **Closing along a limit stops where the end stops standing on it**: where the stroke at the end turns parallel to the limit (past it the end is no longer the stroke's reach toward the limit, and an S's bowl would bulge and come back in to it), or where the held plane runs within 30 degrees of the stroke (`_MIN_CUT_PLANE_ANGLE_DEG`, past which the face has no measurable extent). A terminal an `ink_inset()` stands a stated reach inside its limit moves along that limit the same way, its ink claim re-solved at every trial under its held plane, so its ink stays at the reach. Every other mouth terminal (a, six, nine) closes by moving on past its end along its own outward tangent, and that travel ends where the tangent leaves the body box (`_ray_box_distance`); e's and @'s mouths are derived (§3.3). Measured at openness 0.8 on the five shipped styles (seed 7; the throat as the mouth chord over its own at 1.0): the s reaches its target on every style (on `neutral-grotesque`, `test-double-storey` and `test-single-storey` it closed only to 0.88 while its ends were cut upright, where that cut came within 30 degrees of the stroke; cut square to the stroke since 2026-12-05, it first stops at 0.5); on `humanist` the dollar sign stops at 0.83 and the six and nine do not close, and warn; every other aperture, the humanist s included, reaches its target. At 0.5 the S stops at 0.69 to 0.80 and the dollar sign at 0.76 to 0.83, each where its stroke turns parallel to its edge. Opening is bound by the 20% travel clamp, the turn and, along a limit, the same two stops; at 1.25 the s, S and dollar sign reach their target on every shipped style.
7. **Edge splitting** (resolver/split.py). Every edge is split at each of its `through` nodes into consecutive segments `<glyph>.<edge>#0..#k` sharing `parent_edge`, `role`, `form`, and the parent's constructed centerline (subdivided exactly — splitting never re-shapes). After this stage all junctions are segment-end phenomena. *(Amended: still true of the GRAPH, which is what B1 asked for, and no longer true of the POSITION for one case. A member declaring `roots:` (§5.1's rail-root amendment) is a segment END at its junction and stands half the host's weight off `junction.position`, because that is what it says. `tests/test_resolver.py`'s `test_every_junction_member_is_a_segment_end` asserts both halves and the exception's own measured invariant.)*
8. **Feature assembly.** Junction member tangents measured from constructed (split) centerlines; terminals get resolved style, cut reference, and cut angle; counters get boundary spans and mouth chords; per-role style slices attached. Emit ResolvedGlyph with `segments` in declaration order (§7.3) and every other sequence sorted by id.

**Determinism and seeding.** The resolver (and every downstream stage) is deterministic given `(corpus, genome, seed)`:

- All iteration over mappings is over sorted keys. No use of `set` ordering.
- All randomness — none exists in v0; reserved for future stochastic style jitter — must flow from `numpy.random.Generator(PCG64(seed))` threaded through explicitly. `seed` also lives in the genome.
- **What the seed does today: nothing to an outline.** The build seed (`build(seed=…)`, `resolve(seed=…)`, `--seed` on the command line, and `genome.seed` when none is given; every shipped genome states `seed: 0`) is threaded through the resolver and read by no stage, so every renderer draws the same font at every seed: read 2026-12-09, seeds 0, 7 and 13 give byte-identical charstrings for all six shipped genomes under their own renderers and for `neutral-grotesque` under each of the other six renderers. `tests/test_resolver.py` and `tests/test_build.py` hold it (TEST-PLAN §e.3). A comparison that names "seed 7" (the build digests, the dated readings in TEST-PLAN and the plan) is therefore the same drawing as one at a genome's own seed 0. The one seed that does change a drawing is a renderer option, not the build seed: `handdrawn`'s `seed` (`docs/RENDERERS.md` §11) picks a different hand; the showcase renderers' noise is otherwise seeded from each glyph's own geometry (`render.noise`).
- Floats are IEEE doubles throughout; centerline coordinates are rounded to 1e-6 at the resolver boundary and to integers at the hygiene boundary.
- Compiled OTFs embed fixed timestamps (from `SOURCE_DATE_EPOCH`, default a constant) so two builds are byte-identical.

## 7. Renderer plugin API

> **Writing one?** `docs/RENDERERS.md` is the third-party guide: the same
> contract stated as obligations, what a `ResolvedGlyph` hands you, the three
> ways to be reachable, and a complete worked renderer that is executed as a
> test (`tests/test_api_renderer.py`). This section stays normative; that page
> is how you use it, through the public API of `docs/API.md`.

```python
class Renderer(ABC):
    name: ClassVar[str]                    # registry key, e.g. "monoline", "grotesque"
    relaxes: ClassVar[Relaxations] = Relaxations()   # what it declares it relaxes;
                                                     # nothing, by default
    tier: ClassVar[str] = "standard"       # or "showcase": held to every
                                           # build check, not scored

    @abstractmethod
    def render(self, glyph: ResolvedGlyph) -> RenderedGlyph: ...

@dataclass(frozen=True)
class RenderedGlyph:
    name: str
    contours: tuple[Contour, ...]   # closed cubic contours; overlaps ALLOWED
                                    # (hygiene unions); direction not required yet
    advance: float                  # provisional body advance (body width); the
                                    # spacing engine overrides via profiles
    profiles: EdgeProfile           # left+right ink extreme per sample row (§10)
    closed_counters: int | None = None   # set only under topology "declared"
```

### 7.1 The nominal weight law (normative; )

`model/weight.py` defines the one weight function both the resolver (frame insets) and renderers (default stroke weight) use:

```
w(θ, role) = W_role × ( contrast + (1 − contrast) × |sin θ|^1.5 )
```

where θ is the centerline tangent angle from horizontal (θ = 90° vertical → `w = W_role`; θ = 0° horizontal → `w = contrast × W_role`), `contrast` is `StyleSlice.contrast`, and `W_role` is the role's vertical-reference weight from §7.2. Renderers may deviate locally (tapering, counter regulation, optical corrections) but nominal weight is what TEST-PLAN §f2's measurements and the resolver's insets assume, within stated tolerances.

**A round's axis is tilted by the genome's stress** (rule, 2026-12-11). On the `bowl` and `loop` roles the law reads the tangent against an axis tilted by `weights.stress` (degrees, `StyleSlice.stress`; positive where the thick strokes lean back, thick at the lower left and upper right), normalised so the round's vertical keeps `W_role`:

```
w(θ, role) = W_role × f(θ − stress) / f(90° − stress),   f(a) = contrast + (1 − contrast) × |sin a|^1.5
```

This is the form `tools/measure_bowl_modulation.py` fits to the population's o and bowls, so the genome value is that fit's parameter (`o_stress_deg`: sans classes −0.0 to 2.5 degrees, serif 5.9; slab subclass 3.0, transitional 2.4, old-style 10.8), and the probe reads it back off our own build (`tests/test_stress.py`: 3.0 at 3 on `serif-slab`). The tilt redistributes a round's weight around its turn and moves no vertical tangent. Every other role reads the untilted law: a stem stays the stem, a level arm and a crossbar stay what they measure, a diagonal stays on the 1.5 calibration below (measured with no tilt), and the shoulder's ramp and the tail's turn are their own rows. The resolver reads the same function for its insets, so a stated stress moves skeletons too (at most 1.0 unit under `monoline` on `serif-slab` at 3.0). `weights.stress` is optional; a genome that states none draws the vertical axis, and the tilt is then not evaluated at all, so every build that states none is byte-identical to the untilted law's. The transitional draft states its subclass's 2.4 (2026-12-11, `o_stress_deg`'s transitional reading); no shipped genome states one (`docs/PLAN.md`, *Stroke modulation*). One stress tilts every round (decision, 2026-12-11): the population's lowercase b d p q and c tilt further than their o in the serif subclasses (transitional +6.8 degrees sd 6.9 over the o on b d p q, inside one sd; old-style +10.2 sd 4.4), but their capitals' D, P, C and G tilt as their O, so a second tilt keyed by role or structure would draw on the capitals what the population does not; the reading and its rule are in the plan.

**The one description-side input to this law is `taper:`** (DESCRIPTION-SPEC, DESCRIPTION-SPEC). It **multiplies** the law's output and does not enter it: `w(s) = w(θ, role) · m(s)`, where `m` runs linearly in arc length from 1 at a stroke's wide end to the declared ratio at the end the description names, or from the ratio at both ends to 1 at the waist when both are named. The law's own module is unchanged as a function, and both documented exemptions compose correctly: `$shoulder.taper` still replaces `contrast` and the multiplier then applies to the result, and a `crossbar` still returns `crossbar_weight × stem` flat, because that absoluteness is about the **angle** and not about the arc. Multiplying rather than replacing is deliberate: `$shoulder.taper` replaces `contrast` because the measured arch apex says the law is *wrong* there, whereas nothing about a tapering bar says the law is wrong — a vertical stroke should have full weight, and the population says the *bar* narrows. The two statements stay separable, so a genome that raises `contrast` still gets a stroke whose ends stand in the declared ratio. The ratio is in (0, 1] by grammar, which is what keeps the resolver's body-box check sound while it still reads the untapered weight.

**The 1.5 exponent is canonized** (M3 closure; decision 39). It is calibrated, not chosen: `tools/measure_diagonals.py` measures perpendicular thickness on every pure diagonal of v w x y z k in all three references (41 strokes, 44°–76°; table in `model/weight.py`), and least-squares over those points plus stems and bars puts the minimum at p ≈ 1.5 (rms 0.0521 vs 0.0531 at p = 1; cos-blend and elliptical-pen laws fit no better, so the smallest edit to the stated law was taken). Measured diagonals run 0.88–1.06 × stem, mean 0.96 — an earlier claim that references cut diagonals to ~0.83 × stem was a misread (the figure was one reference's *horizontal* bar weight); the diagonal glyphs' excess ink was joinery and frame placement, not the law.

**Re-measured on the caps and digits, law unchanged (M4 closed 2026-08-30).** `tools/measure_diagonals.py` was extended to the uppercase diagonals (A K M N V W X Y Z) and the digit limbs, giving **98 accepted diagonal strokes across 18 glyphs and 3 references, 44.5°–76.2°**, each normalized by its own **zone** stem (every reference's cap stem is heavier than its lowercase stem, so any caps ratio divided by the lowercase stem is 5–12 % too high — a normalization error that had crept into the M4 corpus notes). Findings:

- The corpus's earlier claim that M's diagonals measure 0.777–0.78 × stem is **not reproducible** and is the same misread as before: over the the v1 fit set M's two diagonals measure 0.754–0.948 over the cap stem, while the claimed figure is, exactly, one reference's f-bar and t-bar over its lowercase stem.
- The digit 4's limb at ≈ 0.79 **is** real: 25/25 scanlines, max edge residual 0.0 u, edges at 54.85°/55.22°, confirmed by an independent normal-ray probe and by a FreeType rasterization at 1200 ppem (0.796).
- But it is **not a function of angle**. In the 55–58° band, across the same fonts, the data spans 0.788 (a 4's limb) to 1.049 (an x) — a factor of 1.33 at one angle. Over all 98 diagonals r²(θ) = 0.074 and the sign is *negative*. A single constant 0.926 with no angle term fits the diagonals better (rms 0.0562) than the best two-parameter angle law (0.0710).
- Refitting anyway would put p ≈ 3.5, a 5 % rms gain, at the cost of ≥ 0.03 on 18 well-fitted strokes (k/K legs, x/X, Y, Z, z). **Not taken.** The real effect is per-limb, not per-angle: a diagonal subordinate to a full stem or a dominant limb runs ≈ 0.85 × its primary (4's limb, M's second diagonal, w/W's inner limbs), which is a role/weight statement the law does not express and which no exponent can.

**A counter is never sharper than the disc it holds** (rule, 2026-12-10). The law sets a rail's distance from the centreline; where that offset turns towards its own white tighter than a disc of `COUNTER_RADIUS_STEMS` (0.527) stems rolls -- a short quadrant, or a centreline curling tighter than its half-width, where the offset folds -- the grotesque renderer draws the disc's arc there instead, tangent to the offset at the two points where the disc rests (`render/grotesque.py`, `_Stroke.rounded_rail`). The radius is the population p05 of the double-storey a's bowl counter's least radius of curvature (`a_counter_least_radius_over_lc_stem`, `tools/measure_bowl_modulation.py`). Two tight stretches closer than the disc's radius share one disc where that disc lies in the white, and where it does not each takes its own (rule, 2026-12-11): a stated stress puts a kink in a rail where its centreline's curvature steps, and merged with the counter's tight turn beside it, the shared disc did not fit and the turn lost its own (the slab a at 3 degrees, 0.526 -> 0.362 stems). A stretch within the disc's radius of a stroke's end is left as drawn (an end is a cap's or a junction's), and so is an arc that moves the rail by less than a font unit, one whose disc does not lie in the glyph's white (a counter narrower than the disc, a rail inside another stroke's ink), and every `spine`, whose turns are its own row's (`s_spine_exponent` through `$spine.tension`). The same probe reads the a's short lower quadrant against the o's at equal edge angles (1.10 and 1.22 of the o's at 45 and 22.5 degrees); paired against the same face's d at the same corner, less our own build's reading, it thins by its turn within one class sd in every class that has a build, so the law draws no term for a quadrant's span (decision, 2026-12-11; `docs/PLAN.md`, Stroke modulation).

**A fold leaves no notch** (rule, 2026-12-11). Where a centreline curls tighter than its half-width the inner rail folds; the renderer drops the stretch that runs backwards, bridges it by a chord and cuts the outline where the two wings either side cross, dropping the loop between (`_without_swallowtails`, 2026-12-09). Where the wings do not cross, the chord and the far wing cut a notch of white into the stroke's own ink, and the outline is bridged instead from the near wing's end to the far wing where it passes nearest, when the notch runs deeper than the union's nick pass fills (an eighth of a stem) and its mouth is no wider than that and under half its depth (`_bridged_spike`). The case that needs it: the at's sweep turns under its stem's foot tighter than its half-width, and its centreline's curvature steps at a knot inside the fold, so the far wing starts at the knot; under a stated stress of 1 to 12 degrees on the transitional draft the near wing's end stood 0.6 to 3.4 units clear of the far wing and the notch ran 35 to 38 units back into the stroke (a contour of its own at 1.0, a hairline at 2.4 and 3.0). A shallower notch is the nick pass's, which fills it after the union (the neutral grotesque's at cuts one 9.5 units deep, untilted, and draws none).

### 7.2 Role → constructor/weight parameter table (normative; )

Parameters bind by **role**, never by form. Aliases are deliberate co-variation (one genome number moves an anatomical family); distinct entries are deliberate isolation (so TEST-PLAN §f5's causal independence holds).

| role | curvature parameter | vertical-reference weight W_role | other |
|---|---|---|---|
| stem, arm, leg, crossbar-as-line n/a | — | crossbar: `crossbar.weight × stem`; others: `stem` | |
| bowl | `bowl.squareness` | `bowl.weight × stem` (measured round-side boost ≈ 1.03; refdata §2) | |
| loop (role) | alias → `bowl.squareness` | alias → `bowl.weight × stem` | the two bowls of binocular g co-vary, as they must |
| tail | alias → `bowl.squareness` | `stem`, thinned toward the round's horizontal: the contrast law's `contrast` reads `bowl.weight × contrast` on a tail, so it leaves its stem at the stem's weight and runs horizontal at the round's | A tail's bottom reads the o's bottom in every sans class (`g_`/`j_`/`J_tail_weight_bottom_over_o_bottom` 0.985–1.046 of the round, against 0.957–0.984 for a stem-weighted tail; `tools/measure_tail_weight.py`, 2026-12-03). A tail weighted as a round outright would stand heavier than its stem at the tangent join, and the `turn` node the two share on a frame limit is inset by the heavier half-weight (`_apply_insets`), which bent the J's and the g's stems 4.8–5.0 units on `demo-contrast`. |
| shoulder (form `arch` or `arc`) | arch geometry from `spring`/`entry_angle`, no squareness (fixed constructor crown; ledger 7); arc curvature alias → `bowl.squareness` | apex weight = `shoulder.taper × stem`, blended from `stem` as tangent goes vertical→horizontal — the shoulder's own law **replaces** the global contrast law on shoulder edges | a's hook (arc) shares `taper`; `spring`/`entry_angle` are arch-only, and DESCRIPTION-SPEC §4.5 says so honestly |
| spine | `spine.tension`, `spine.inflection`, `spine.slope`, `spine.cusp` | `stem` (contrast law applies), except at the **waist**: between the inflection and the steepest point the spine reaches on either side (the S's bowl sides, where it runs vertical) the law reads no shallower than that point, so the spine carries the stem from side to side and only the crown and base arcs thin by `contrast` | The population's spine is a main stroke at every contrast: `S_spine_over_lc_stem` 0.97–1.40 and `s_spine_over_lc_stem` 0.90–1.62 over the 78 faces, heavier the more contrasted the face (r −0.41 against `o_contrast_h_over_v`), while `S_crown_over_spine` tracks the contrast at r 0.96. The bare law read the waist at its own shallow tangent and at `contrast` 0.52 reversed the stress (spine 0.61 stems under bowls of one). A spine whose inflection is already its steepest point (the brace's) has no waist. An arc-position weight *profile* with no angle term stays a recorded negative result: it costs S 0.04 by flattening the vertical extremes the law gets right. Recorded at `render/grotesque.py` `_spine_waists`. |
| link | alias → `bowl.squareness` (form `arc` since  — a grotesque binocular link is an uninflected C-curve; spine isolation is structural, so the v0.2 `link.tension` entry was retired) | `stem` | |
| ear, spur, tittle | — (line/loop defaults) | `crossbar.weight × stem` (ear) / `stem` | |

**Frame-scoped role overlay** (`genome.cap_roles`; M4). Roles are styled per *frame*, not only per role: caps carry their own `weights.cap_stem` (measured 94.7 pm against the lowercase 87.9) and their own overrides of any role parameter. `crossbar.weight: 0.88` sits there — measured cap bar / cap stem 0.866–0.892 over the v1 fit set, mean 0.881, against the 0.82 the *lowercase* e bar gives. Applying the lowercase number to caps drew T's bar at 159 u where the references draw ~173, and was what put T's neck junction outside §b's tee band (1.271 against the references' own 1.047–1.225 measured with the same probe).

**Role-scoped terminal overlay** (`genome.terminal_roles`; 2026-09-07). Its sibling one axis over: `cap_roles` scopes a role block by *frame*, `terminal_roles` scopes the `$terminal` block by the *anatomy role of the stroke a terminal ends*, so "square at the stem feet, oblique at the aperture" is sayable. Defined in §5.2 under the cut geometry, where the trio it overlays is defined.

`shoulder.taper` (`genomes/base.yaml` 0.89; the genomes derive it per class from `n_arch_weight_at_crown_over_lc_stem`, the crown's own thickness read perpendicular to the ridge over 72 faces, 2026-09-27: 0.83 grotesque, 0.82 humanist, 0.64 serif) = arch-apex/stem. Note it is *not* multiplied with the contrast law — earlier drafts under-specified this; the measured apex is heavier than `contrast × stem` would give. And the apex is not the arch's thinnest point: the population's arch is a weight **ramp** along its length, about half a stem where it leaves the stem (`_at_fifth_`, 0.53) and a full stem down the far side (`_at_descent_`, 0.94), on every class. The tangent's angle cannot say so — the springing and the descent are equally steep — so the shoulder's law reads the direction of **travel** as well (decision 20 extended): `$shoulder.rise_weight` where the arch travels straight up, `$shoulder.fall_weight` straight down, `$shoulder.taper` at the crown; the renderer reads the ramp by **position** — one quadratic through the two ends and the crown in the fraction of the arch's horizontal extent, in writing order, which is how the population's ramp runs (a blend by the tangent's angle pinched the crown, where the angle turns fast; two straight halves met at the crown with a slope change the eye read as a corner). An arch that ends in a hook — a free terminal on the crown's half of the glyph, nearer the crown's height than the glyph's opposite extreme: the r's arm, the f's and the double-storey a's hooks — keeps the crown's weight to its tip; the n's foot and the u's left top lie past half way and are the ramp's full end. (The rule first compared the free end with the arch's other end, which the a's hook, curling down past its stem top, failed.) The resolver's own reading of a shoulder's weight (`WeightLaw.weight`, the inset at a frame limit, the apex an arch is built to) stays the angle law, symmetric in travel, which agrees with the ramp at the crown; where the ramp ends heavier than the stem the body clamp keeps the ink at the body's edge. The two ramp ends bind their rows as proxies and the genomes carry values solved against them on their own builds, as `$shoulder.entry_angle` does.

### 7.3 Contract requirements (normative)

- The renderer may use **any strategy** to produce contours. Centerline expansion is one strategy (adequate for monoline). **Two-sided construction** — inner and outer contours built independently, anchored to skeleton features — is first-class and is what the `grotesque` renderer uses; print quality requires it. The contract is *features in, contours out* — NOT "return a width function".
- **A renderer may redraw the skeleton** it is given before it strokes it — lean it, bulge it, wobble it — provided it moves every record with the centrelines: `render.deform` (`api.renderers.deform`) applies one point mapping to centrelines, junctions, terminals and counter mouths together and leaves `frame` and `style` alone. The mapping must keep orientation — a mirror or a fold would leave every counter span's `side` naming the wrong rail — and `deform` raises where its Jacobian determinant is not positive. Nothing is exempted by doing so: the frame check reads the ink against the reach box of the glyph the build handed over — the frame and the centrelines as resolved, not as moved — so a renderer that moves ink more than a stem past it declares the `ink_reach` it needs, and hygiene's counter check holds the drawing to the closed counters the description declares.
- **Frame obligation:** all ink lies within the body box and the flat metric limits, except (a) round extremes overshoot the vertical frame by `frame.overshoot ± 1` unit, and (b) terminal styles that extend past their node (§5.2). Tolerance elsewhere: 1 unit. The corpus side of this contract is enforced by a validator: no *description* may place nominal ink outside the body box, so a renderer meeting this obligation never has to clip. Because of (b) the body box is the BODY and not the ink: a population ink-width row measures the body plus the ink a renderer draws past it (a serif's slab), so a generated genome binds each width to its members' rows less the ink its own renderer draws past each body (`tools/generate_genomes.py` rule R7), and the drawn ink lands on the class's row.
- **Frame check** (enforced; on for every renderer). The build driver holds every glyph's cleaned outline to a coarse form of the obligation above: every on-curve point lies inside the **reach box**, the bounding box of the frame box (`body_left..body_right` × `descender..ascender`) together with the glyph's own centrelines, grown on every side by `style.stem_width + relaxes.ink_reach × frame.upm`, and a glyph that leaves it raises `FrameError`. `Renderer.relaxes` (`Relaxations`) is the only door to more room, and it is a declaration on the class, held to: the build reads `relaxes` and `tier` off the engine's class, and an instance that sets either of its own is a `ContractError`. The three standard renderers declare nothing; of the showcase renderers only `handdrawn` declares an `ink_reach` (0.05), and `inline` and `stencil` declare their own counter count (`docs/RENDERERS.md` §8, §11).
- **Topology** (enforced; never off). Hygiene's counter check (§8 pass 6) compares every cleaned outline's enclosed regions with a closed-counter count. Under `Relaxations.topology = "preserved"` (the default) the count is the description's, and a `RenderedGlyph` that sets `closed_counters` is a `ContractError`; under `"declared"` the renderer must set `closed_counters` on every glyph (`None` is a `ContractError`) and the outline is checked against that number instead. A glyph that has stroke segments and whose cleaned outline is empty is a `ContractError` under either: there would be nothing to count.
- **Tier.** `Renderer.tier` is `"standard"` (default) or `"showcase"`, validated at definition and registration. A showcase renderer is one whose purpose is to look unlike the reference population: it is held to every build-time contract check (determinism, hygiene, the counter check against what it declares, the frame check against what it declares) and is **not** scored against the reference population — `api.evaluate` and `phene-type eval` refuse it, saying so.
- **Overshoot extent** (M2-canonized rule, ruling G): the centerline is displaced outward by `overshoot × |cos θ|` (θ = tangent-to-limit-line angle) over the **maximal monotone run owning the touching extreme** — zero on straight runs, stems and flat tops, full at the extreme itself, fading to zero where the run ends. A cut terminal lying on a curve that owns an overshoot run moves with the run (it is not anchored to the flat metric). **The descender line is a limit for this rule too** (M3-closure): a round extreme placed at `descender` overshoots below it exactly as round tops overshoot the x-line — measured: a reference y bottoms 24u/2048 below the same face's flat p descender; y's hooked tail reproduces this (ink at descender − 10.5).
- A conforming print-quality renderer must implement: junction tapering (magnitude + extent, §5.1); axis-dependent weight (the §7.1 law with the §7.2 role table); overshoot on round extremes; **counter regulation** — adjusting inner contours within `StyleSlice.counters["tolerance"]` (fraction of local stroke weight) toward the target areas implied by `counters["area"]` × the **nominal constructed** area (1.0 = no-op), without moving outer contours; cusp resolution on the spine (`$spine.cusp`: smooth | cusped); cut references and terminal styles per §5.2. Ink traps and serifs are reserved. **Reconciliation**: the renderer's obligation is only ever relative to the *nominal* area — the ±10% comparison against measured *reference* counter areas is an EVALUATION gate (TEST-PLAN) on the corpus + genome, not a renderer obligation; when that gate fails with `counters.area: 1.0`, the fix is corpus-side (as it was for a at M2), not a renderer chase toward reference numbers.
- **Stroke ends.** A renderer reads a stroke's ends through two records, and they answer two different questions. `Terminal` is a **free** end — the end of a stroke that meets nothing — and carries the dressing, the direction and the resolved cut plane a cap needs. `JunctionMember.stop` is **this stroke ends here**, true of a member whose own stroke stops at the meeting rather than flowing through it; it is the corpus's own statement (`terminals: {<node>: {stop: true}}`), not a reading of the graph.

  The two are orthogonal and the distinction is load-bearing for a *device* renderer, because B and D have **no free stroke end at all** — their stems begin and end where a bowl attaches — and a serif renderer that reads only `Terminal` draws nothing on either glyph. Eighteen sites in the shipped corpus are of that shape (the double-storey a's stem foot joined them on 2026-11-29, when its spur came to leave the stem there), and the serif renderer once recovered them with a heuristic over the junction taxonomy. The corpus states them now; the heuristic's remaining clauses — *a serif slabs a stem head, on a metric line* — are the **device's** business and stay in the device.

  A stop is **not** a `Terminal`: putting one there would make every centreline-expansion renderer cap a stroke in the middle of a glyph. The rule for a renderer is therefore: cap what `terminals` lists, join what `junctions` lists, and attach a device at a member that says it stops.

- **Emission order.** `ResolvedGlyph.segments` is emitted in the order the corpus file **declares** its `edges:`, and `Segment.order` states that position on the record itself (0-based, dense, unique within the glyph, equal to the index in `segments`). A renderer that chooses contour order, or a contour's start point, **follows emission order**; **no renderer may re-sort segments by name**. An id is a spelling — the resolver emitted `tuple(sorted(..., key=segment.id))` and the renderers sorted on the `#N` suffix, so contour order and contour start points were a function of how an edge happened to be spelled and every rename was an F7 event (the `six` finding of the nomenclature pass: renaming that glyph's `sweep` edge to `arc` moved it from after `loop` to before it and rotated a start point in a build whose curves had not moved at all).

  The order of a glyph the corpus does not write out edge by edge is defined from its source declaration, and these three rules are exhaustive:

  1. **`construction:`-derived alternates** (C D S W h p q d and the quote family) — each image edge keeps its **source** edge's declaration index. A transform renames an edge and may reverse it; it never adds or removes one, so the source file's order is total over the image's edges.
  2. **`use:`-welded device edges** — welded **after** the host alternate's own edges, in `use:` order, and within one use in the device's own declaration order (`device.edges` is read as the device names it). A glyph that declares no edge of its own — the en and em dashes — then takes the device's order alone, from 0.
  3. **`symmetry: generates:`, `attach:` and `stack:`** — these generators write *nodes* and *waypoints* and rewrite existing edge records in place; they introduce no edge id, so declaration order is untouched.

  Splitting an edge at its through-nodes keeps that edge's pieces **adjacent and in path order**, so `Segment.order` is also the within-edge path order a renderer needs when it re-joins the pieces of one stroke.

- **Canonical boolean-operand order.** Every set of contours a renderer hands to a boolean operation — its own `hygiene.union`, and the `RenderedGlyph.contours` the build driver's `hygiene.clean` unions — is handed over in `render.geom.canonical_order`. **Union input order is a function of geometry alone, so no rename and no reorder of a description can change the union's output.** The key, every part of it geometric and none of it a name, an id, a role or a position in a list:

  1. the contour's bounding box `(min x, min y, max x, max y)` over its control points;
  2. the number of cubics;
  3. the signed area (which also separates the two windings of one ring);
  4. the **rotation-canonical point cycle** — the smallest rotation of the contour's cubics — as the total-order tie-break. Two contours that reach this and still compare equal draw the same ink in the same direction from the same points, so their relative order cannot matter.

  Why it is required: `skia-pathops` resolves *near-coincident* geometry differently depending on the order its operands arrive in — the degeneracy class `hygiene.union`'s own docstring documents — so an unordered hand-off makes the finished outline a function of how the description is spelled and ordered, which is exactly what the emission-order rule above exists to prevent. The two rules divide as follows: **emission order governs which stroke a renderer builds when** (and therefore which pieces merge into which run, and which stroke owns which terminal); **the canonical order governs what the union is given**, and the contour order of the finished glyph is the union's own.

- Renderers must be pure and deterministic and must not read files, genomes, or global state. Noise is permitted only when it is derived from the input geometry through `render.noise` (`geometry_seed`, then `value_noise`/`value_noise_2d`), which reads the centrelines and nothing else; any other source of variation — `random`, the builtin `hash()`, a clock, the glyph's name, state kept between calls — is not.
- Renderers must not fail on any valid corpus character. A renderer that needs a per-character special case is evidence of a description-language defect; file it against DESCRIPTION-SPEC (the anti-escape-hatch rule).

v0 renderers:

- `monoline` (M1): strokes centerlines at uniform `stem_width`, cut or round caps, naive junction overlap (hygiene unions). Exists to prove descriptions are renderer-agnostic and to expose skeletons (TEST-PLAN §f2 measures spring positions on monoline builds; ).
- `grotesque` (M2): two-sided construction per the obligations above.
- `broadnib` (showcase): sweeps a rectangular broad nib at a fixed angle along every centreline; thickness from the pen, not the weight law (`docs/RENDERERS.md` §11).
- `inline` (showcase tier): the `grotesque` letter with a white line cut down every stroke; declares its counters (`docs/RENDERERS.md` §11).
- `handdrawn` (showcase tier, not scored): the skeleton redrawn through `deform` by a marker-pen hand, round-capped strokes whose width breathes on geometry-seeded noise; `docs/RENDERERS.md` §11.
- `stencil` (showcase, `docs/RENDERERS.md` §11): the grotesque letter cut by bridges so no counter is closed; declares `topology="declared"` and zero closed counters.

Registration: `render.registry` maps name → class; third-party renderers via the `phene_type.renderers` entry-point group.

## 8. Outline hygiene (shared, policy-free)

**The chain is iterated as a whole** (pending review). Passes 4 and 5 already fed each other — rounding makes segments collinear that were not, merging them moves control points back off the grid — and pass 5 also feeds **pass 1**: rounding can put two outline points that were a fraction of a unit apart onto the *same* integer, turning a simple contour into a self-touching one that only the boolean union can split back apart. Monoline's `M` did exactly that (its left stem's rail and its left diagonal's rail arrive at the cap line 0.4 units apart), so `clean(clean(x))` returned three contours where `clean(x)` returned one. `clean` therefore runs the whole chain to a fixed point, not just its tail; both iteration caps are guards and are never reached on this corpus.

Input: RenderedGlyph contours (possibly overlapping, arbitrary direction). Output: compile-ready contours. No aesthetic decisions — any operation here must be a no-op on already-clean outlines.

Ordered passes:

1. **Boolean union** via `skia-pathops` (stack addition; decision 10). Its answer is checked against its operands -- its bounds, the largest operand's area, and its fill just under half a unit either side of every piece of its own outline and of the operands', read by the winding rule on the operands themselves -- and the reversed winding is taken where only that answer agrees (`hygiene.union`). Coincident geometry (two equal round caps at one node, four butt ends where two rings touch) is where skia's answer can keep its bounds and area and still be wrong. An answer must also ink no point twice (its even-odd and nonzero fills agree); where neither winding gives an answer that passes, the operands are snapped to a 1/64-unit grid, where nearly coincident arcs coincide or stand apart, and unioned both ways again.
2. **Direction normalization**: outer counter-clockwise, holes clockwise.
3. **Extrema insertion**: on-curve points at x/y extrema.
4. **Point reduction**: merge collinear/coincident points, drop degenerate segments; tolerance 0.5 units; never moves the outline more than that.
   Then **refitting** (`refit_curves`, rule 2026-12-10): each smooth run of curve pieces -- every interior node's tangents parting by no more than 1 degree, none horizontal or vertical -- is redrawn as the fewest cubics that span whole pieces and stand within 0.25 units of them both ways on samples every two units. Corners, lines and horizontal/vertical extremes end a run and keep their nodes and tangents (an extreme's handle exactly on its axis); a refitted cubic keeps its ends' tangents, so a run's interior nodes stay G1, holds the pieces' area exactly, and may not add an extreme. A run that cannot be drawn in fewer pieces, or whose coordinates are already whole units, is left as it is, which keeps the pass a no-op on the chain's own output. It sits after the merges (a sub-unit piece is gone before it can read as a corner) and before rounding (which then rounds long handles, not 3-to-5-unit ones). On the six shipped builds (seed 7) it takes the whole font from 5,799-7,122 coordinate pairs to 3,473-4,570.
5. **UPM rounding**: coordinates to integers.
6. **Sanity**: every contour closed, nonzero area; the raster's enclosed background component count equals the ResolvedGlyph's **closed** counter count — or, for a renderer that declares `topology: declared` (§7.3), the count it states on the `RenderedGlyph`.

**The start point is chosen from the geometry.** Once the chain is at its fixed point, every contour is rotated to start at its lowest, then leftmost, on-curve point (ties broken by the rotation itself); segments, direction and contour order are untouched. Where a contour starts carries no ink but sets every byte of its charstring, and the chain alone leaves it to chance: the path-boolean library's builds for different platforms place redundant collinear vertices differently on identical input, and merging such a vertex in pass 4 rotates the contour to begin at the merged line. Measured on the fourteen builds, that alone made macOS and Linux disagree on eleven charstrings with identical ink; with the rule they are byte-identical.

## 9. Spacing engine and OTF compilation

**Sidebearings** (spacing/sidebearings.py) — the formula, stated as the normative integral:

For a glyph's right side with edge profile `r(y)` (rightmost ink x per row) over the spacing band `Z`, let `R = max_{y∈Z} r(y)`, `cap = depth × x_height`, `span` = the glyph's own frame span and `ρ` = the fraction of `Z`'s rows on which the glyph carries ink. The right sidebearing `s` solves

```
∫_{Z ∩ ink}  min( (R + s) − r(y),  cap )  dy   =   area × x_height × span × ρ
```

Left side symmetric (the bare form above is the x-frame `flat` case, whose two multipliers are 1; see **Multipliers** below). Solvable iff `area × class multiplier × frame multiplier < depth × |band|` — `span` and `ρ` appear on both sides and cancel, so one condition covers every glyph; the validator checks this for the genome before building.

**A side is spaced from its BODY line (2026-10-06).** `R` above is not the side's extreme ink but its **body line**: the extreme over the rows between 0.2 and 0.8 of the glyph's frame (`sidebearings.BODY_ZONE`, `side_body`), falling back to the extreme where that zone holds no ink. Rows whose ink reaches past the body line — a serif, a spur — carry NEGATIVE white in the integral, and the side is classified on its profile pulled in to the line, so a serifed stem is a `flat` side as the sans stem it is built on. The font's sidebearing is then measured from the true extreme as before. Why: spaced from a serif's tip, a stem sits at the depth cap (the serif reaches 0.155 x-heights on the serif class, the cap is 0.15), and the solve is knife-edged — the transitional draft's n read −0.13 stems at its tip where the serif class reads +0.26, and its lowercase median sidebearing 0.009 x-heights against the class's 0.058. Calibrated on the 72-face population (`tools/calibrate_sidebearings.py`, which reads sides exactly as the engine does): every serif face's stem side becomes `flat` (11 of 34 were from the tip) and the serif class's flat multiplier tightens to 1.047 ± 0.018; the sans classes move by at most 0.05 with unchanged within-face spread; zones 0.2–0.8 and 0.3–0.7 agree to 0.02, and depth 0.15 stays the best-conditioned of 0.15–0.40 for every class.

**The spacing table (2026-10-06).** The multiplier on `area` is the genome's own when it states one: `spacing.x_flat … cap_open`, one ABSOLUTE multiplier per frame and side class (class × frame in one number), read off its style class's population by `tools/measure_spacing_multipliers.py` with the body-line reading and written by the class rule like every other dial. `CLASS_MULTIPLIERS × FRAME_MULTIPLIERS` below remain the fallback for a genome that states no table. The table is what lets one engine space a serif face: its designers give flat sides about 5% more white than a sans face's (x flat 1.047 serif, 1.017 grotesque), and at the depth cap that decides whether a serif clears its neighbour. Measured on our builds: the lowercase median tip sidebearing reads 0.061 / 0.069 x-heights on the two serif drafts against the serif class's 0.058, and 0.091 on the neutral grotesque against the grotesque class's 0.092 (0.082 before).

**A spanning side (2026-11).** The open side of a bracket, parenthesis or brace reaches its widest both below its frame band and above it, with its body line inside (`sidebearings.spans_frame`; a stem's outer side, j's hook and C's terminals are not). Such a side is read over the glyph's whole ink height (`spanning_profile`) and takes `spacing.spanning`, measured the same way off the population: over the frame band grown toward its single widest row the engine saw one arm of a bracket and not the other and spaced it from its stem like a letter's counter (`[n` 0.26 x-heights stem to stem against the population's 0.42), and over the whole height it lands within about 0.02 x-heights of what designers draw on all three. The side keeps its band class, which is what kerning reads.

**The band follows the glyph's own frame.** `Z` is `genome.spacing.band × span`, where `span` is cap height for a glyph with `frame.vertical: cap` (caps **and** digits) and x-height otherwise — the same relative band, scaled. This supersedes 's "one physical band font-wide, identical for lowercase and caps", which was measured to be wrong: a glyph whose widest ink is above the x-height band (`T V W Y 7`) was spaced from an in-band slice of itself and came out with sidebearings *inside its own ink* (`T`: advance 235 against 560 units of ink, sidebearings −162/−163), 50 full-extent collisions on the shipped corpus and a §c kerned max deviation of 0.2782. It is also how HT LetterSpacer treats caps (its per-category reference glyph fixes the band: `x` for lowercase, `H` for uppercase). The frame kind is carried to the engine by `build/driver.py`, the one stage that can see `corpus.characters[name].vertical`; the resolver stays frame-blind.

**Blank rows do not eat the target.** Rows with no ink are integrated over on *neither* side: they leave the integral and the target carries the ink-row fraction `ρ` with them. The two halves are one change — dropping the rows alone makes the target unreachable, scaling alone changes nothing. This supersedes the earlier "rows with no ink contribute `cap`", which starved low-ink glyphs: `period` inks 12 of 64 rows and was given a sidebearing of 0.051 x-heights where the references draw 0.143–0.175. Measured after: `period` 0.131, `comma` 0.097/0.126, and its §c sidebearing deviation falls from 0.185 to 0.023 x-heights. `ρ` cancels for any glyph that inks the whole band, so every full-height glyph is unchanged and the class multipliers re-derive to M3's shipped values within 0.1% (`tools/calibrate_sidebearings.py`).

Consequence of the two together, worth stating because it is the design intent: `target / |Z|` — the *average* white a side must hold — is `area × multiplier × frame_multiplier × x_height / |band|`, one number for every frame and every ink coverage. A flat-sided glyph gets the same sidebearing whether it is `H`, `n` or `period`.

Worked arithmetic for the neutral genome (this is where `area` comes from — derived, not guessed; refdata §5): a reference n at upm 1000 has rsb ≈ 69 and an almost-flat right profile over the band `|Z| = 1.04 × 525 ≈ 546`. With `depth = 0.15` (cap ≈ 79): the stem rows (~85% of Z) contribute ≈ 69 each, the receding arch-top rows (~15%) saturate at ≈ 79, giving `A ≈ 546 × (0.85×69 + 0.15×79) ≈ 38.6k ≈ 0.14 × 525²`. Hence `area: 0.14`. Cross-checks the engine must land near (refdata §5, per-mille): n sidebearing/stem 0.73–0.88; o lsb / n lsb 0.45–0.66; n-o gap / n-n gap 0.72–0.83; o-o / n-n 0.52–0.66.

**Multipliers.** Two, both from geometry and never per-character tables, both derived by `tools/calibrate_sidebearings.py` running this engine on the references' own outlines:

- **Side class** — the shipped set is **four**: `flat`, `round`, `diagonal`, `open` (1.000 / 0.889 / 0.981 / 0.976). *(This corrects the five-name list `flat, round, diagonal-in, diagonal-out, open` used in the kerning paragraph below and in M3's own text. `diagonal-in` and `diagonal-out` were never separate classes in the shipped classifier: the sign of the `asymmetry` descriptor already carries the in/out direction and `|asymmetry|` alone selects the class, so splitting it would have produced two classes with one measured multiplier between them. Four classes × four = the 16 ordered class pairs the kerning plan actually emits.)*
- **Frame** — `x` 1.000, `cap` **1.067**. Measured as the median, over the classes measurable in every design and every frame, of the required multiplier over the shipped class multiplier, cap level ÷ x level: the two reference designs land 2.4% apart, the tightest agreement of any constant here. Cap-frame `flat` sides are excluded from that median because every reference's saturate the depth cap (the references' `H` lsb reaches 0.154 x-heights against `cap = 0.15`), so the inversion returns the saturation ceiling whatever the reference drew, and one design has no measurable cap-frame flat side at all. The recorded residue: our cap-frame flat sides land at 0.144 x-heights against a reference 0.142–0.161.

**Kerning** (spacing/kerning.py, M4): glyph sides classed by profile shape (the four classes above); per class pair the achieved gap (minimum ink distance after sidebearings, over every row both glyphs draw on) is compared to the target gap; residuals beyond a dead zone become class kerns, capped at `genome.kerning.max × upm`. The cap is 0.12 em: the measured strongest reference class (T + lowercase) reaches −0.111 em (refdata §6), so the earlier 0.08 cap would have made reference-grade kerning unreachable. Exceptions materialize as single-pair kerns only beyond the dead zone. **The achieved gap reads the whole ink band, not only the spacing band (2026-11-30):** it is the smaller of the in-band reading and the pair's gap over every row both glyphs draw on, so a `T` before an `h`, `l`, `b`, `k` or `i` — the bar and the ascender at their extremes on one row above the x band — already sits at its target and earns no kern, where the in-band reading saw only the `h`'s shoulder and kerned it like `T|o` (−0.069 em, against 0 in every reference design). The model stays tightening-only: a residual at or below the dead zone, negative included, earns nothing. Outside the model, a clearance guard measures every pair over the same whole ink band: no kern may close a pair past it, and a pair whose outlines collide with no kern at all (an empty bracket pair, a j's descender under the glyph before it) is opened to the guard's margin, within the cap — a collision belongs to a pair, so the pair's kern mends it without moving any other neighbour. **The guard reads the least distance in two dimensions (2026-12-11):** a row reading misses an edge or a corner that falls between two of its rows (7.7 to 8.1 units apart on the shipped builds) and ink that meets the next glyph on a slant, so every pair the plan reads is also bounded from below by its ink's exact reach inside each band between rows, and a pair that bound cannot show the margin clear at its kern is read from both outlines sampled every quarter unit and given the least kern, no less than the planned one, at which the two inks stand the margin apart, within the cap. A pair that already holds the margin keeps its kern (`spacing/kerning.py`, "The clearance guard").

Because the band is now per frame, a **pair** is read on the narrower of its two glyphs' grids — two cap-frame glyphs over the cap band, anything involving an x-frame glyph over the x band, the only band both are drawn across — while each glyph's ink extremes still come from its *own* frame's band, which is what its sidebearing was solved against. A lowercase pair therefore reads on exactly the grid M4 shipped with. The kerning constants were re-derived on the corrected geometry: dead zone 0.0302 x-heights (unchanged — its source, the kern-on disagreement band, does not depend on this engine), response **0.312** (was 0.401; the derivation now sees 74 of a reference's 76 kern pairs instead of 46, and the two designs' estimates converge from a 31% spread to 8%). Re-run on the whole-extent residual, the same derivation over the same v1 fit set reads 0.3203, and over the fit set the selection rule chooses today (four roles, one design each) 0.2760; the constant is **0.276** since 2026-11-30, and `spacing/kerning.py` carries the tables ("Deriving RESPONSE").

**Compile** (build/otf.py): fontTools `FontBuilder`, CFF outlines (cubics native), `cmap` from corpus codepoints, `hmtx` from spacing (an `advance_only` glyph such as `space` takes its advance directly from `genome.spacing.word_space × upm` and has no outline — M1 defect 6), metadata tables from genome metrics + fixed values, kerning as a generated `kern` feature compiled with `feaLib` into GPOS. Vertical metrics: typoAscender/Descender from genome ascender/descender, winAscent/Descent from ink bounds.

**Font-level hints (build/hints.py, 2026-12-11).** The CFF private dictionary carries alignment zones and standard stems; no glyph carries a stem hint, and no outline moves. Rule: a zone is the pair (flat edge, overshoot edge) at a metric line the font draws to. The lines are the genome's baseline, x-height, cap height, ascender and descender — the edges of every frame — and the overshoot edge lies one `metrics.overshoot` beyond the line, above a top line and below a bottom one; figures stand on the cap frame, so the figure height is the cap height's zone. A zone is written only when some glyph's top (bottom, for a bottom line), as the charstrings store it, lies in it. Two zones closer than `2 × BlueFuzz + 1` merge into one spanning both. `BlueValues` holds the baseline zone first and the top zones after it, ascending; `OtherBlues` the descender's; with no baseline zone no `BlueValues` are written. `BlueFuzz` 0 (exact zones), `BlueShift` 7 (the format's default, under every shipped overshoot), `BlueScale` the default 0.039625 unless the tallest zone times it reaches 1, when it is the largest multiple of 1e-6 under `1 / tallest`. The stems are read off the ink, since a renderer's stroke is not always the genome's stem weight: `StdVW` the median ink run across the `l` at a quarter of the x-height, `StdHW` the mean of the `z`'s bottom and top arms on a vertical line through its ink centre, and `StemSnapV` / `StemSnapH` those with the `H`'s stems (at a quarter of the cap height) and the `E`'s arms, distinct and ascending; an entry whose lowercase glyph is not built is left out. Measured 2026-12-11, seed 7, each shipped genome under its own renderer and the slab and the neutral grotesque at 0.4 and 1.4 times their stem weights: every zone holds the flat extremes on its line (H, x, l, d, p, the flat-topped figures) and the round ones one overshoot past it (O, o, g, the round figures); `StdVW` equals `weights.stem` and `StdHW` is `weights.stem × weights.contrast` to the unit (`serif-slab` 91 / 61, `neutral-grotesque` 85 / 70, `demo-contrast` 85 / 44). Under `broadnib` and `handdrawn` the ink does not stand on the lines (the nib's corner 30 units under the baseline, a hand's jitter), so their zones are the genome's and align only the extremes that fall in them. FreeType 2.14.3's CFF hinter applies zones to stem-hint edges only: with no glyph hinted, a line rendered at 9–12 px draws the same pixels with and without the zones (`tests/test_font_hints.py` holds the constraints and the extremes).

## 10. EdgeProfile

```python
@dataclass(frozen=True)
class EdgeProfile:
    rows: int                    # fixed at 64
    band: tuple[float, float]    # font-unit y range actually sampled
    left: tuple[float, ...]      # leftmost ink x per row; +inf where no ink
    right: tuple[float, ...]     # rightmost ink x per row; -inf where no ink
```

Shared helper `render.profiles.from_contours(contours, frame, band=...)` computes this exactly (Bézier root-finding per scanline). `band` reaches it as an argument, in x-heights, because the frame carries metrics and not spacing policy; the caller decides which band that is — the spacing engine passes `genome.spacing.band × span / x_height` so the stored font-unit range is the glyph's own frame's band (§9), while the §c evaluation passes the plain x-height band it measures every font with (TEST-PLAN §c, measurement-band note). The spacing engine and the spacing evaluation both consume EdgeProfiles; the evaluation additionally recomputes profiles from the compiled OTF to close the loop.

## 11. Reference fonts and licensing

Reference data lives in **`refdata/`**, not `refs/`; the name is fixed, and paths in the manifest, the tools and the tests are written against it.

Contents and status (see `refdata/LICENSE-NOTES.md`, which is the authoritative per-file provenance record):

- **The drop-in faces** — the manifest's proprietary entries, copied from a local system installation by the cloner; the manifest gives the family, the version and the path to take them from. **Local measurement only; never redistribute; gitignored.**
- **The open faces** — fetched and checksummed by the manifest's fetch tools from their upstream releases under their own free licences.
- `refdata/metrics/`'s calibration, pair-gap and counter-area records — measured aggregates produced by `tools/measure_refs.py`; facts, tracked. These are the only reference-derived data the harness needs at test time, so CI runs on the open faces alone when the drop-ins are absent (tests marked `requires_proprietary_refs` skip).

Measured anchors used throughout these documents (the v1 fit-set metrics record; the faces are the v1 fit set, which is what these numbers were read over): all three are UPM 2048; stems are identical at 180 units = **87.9 per-mille** (the class anchor — weight is not a differentiator); x-height/em 0.519–0.546; cap ≈ 0.716–0.728 em; alphabetic ascender = cap height (±5); o contrast (horizontal:vertical) 0.80–0.88; overshoot 6.8–15.1 pm; junction darkness 1.11–1.16 (pro) vs 1.33–1.34 (naive boolean); two of the three are **metric clones** (identical advances, kerns within 1 unit) — calibration therefore treated that cloud as two designs, not three (TEST-PLAN §0). *(Re-cut: the fit set is now the selection rule's replication subset, one medoid per style class, so no two of its members can be clones and the collapse has nothing left to collapse; the anchors above keep their numbers and their date.)*
