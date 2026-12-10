// Drive the playground page's script (site/app.js) without a browser.
//
//     node tests/site_page/harness.mjs <scenario>
//
// app.js runs in a fresh V8 context with just enough of a DOM for what it
// touches, and a stand-in Worker whose messages each scenario answers by
// hand, so the order requests and answers arrive in is the scenario's to
// choose.  A scenario that holds prints "ok"; one that does not throws.
// tests/test_site_page.py runs every scenario and skips when there is no
// node on PATH.

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import assert from "node:assert/strict";

const APP = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "site", "app.js");

// --- a small DOM ------------------------------------------------------------

class ClassList {
  constructor() { this.set = new Set(); }
  add(...names) { names.forEach((n) => this.set.add(n)); }
  remove(...names) { names.forEach((n) => this.set.delete(n)); }
  contains(name) { return this.set.has(name); }
  toggle(name, force) {
    const on = force === undefined ? !this.set.has(name) : !!force;
    if (on) this.set.add(name); else this.set.delete(name);
    return on;
  }
}

class Element {
  constructor(tag, id = "") {
    this.tagName = tag.toUpperCase();
    this.id = id;
    this.children = [];
    this.parent = null;
    this.classList = new ClassList();
    this.attributes = new Map();
    this.listeners = new Map();
    this.style = { setProperty(name, value) { this[name] = value; } };
    this.dataset = {};
    this.hidden = false;
    this.disabled = false;
    this.value = "";
    this._text = "";
    this._html = "";
    this.writes = [];
  }
  get className() { return [...this.classList.set].join(" "); }
  set className(text) { this.classList.set = new Set(text.split(/\s+/).filter(Boolean)); }
  get firstChild() { return this.children[0] || null; }
  get textContent() { return this._text + this.children.map((c) => c.textContent).join(""); }
  set textContent(text) {
    this.children = [];
    this._text = String(text);
    this.writes.push(this._text);       // what a live region was told, in order
  }
  // Enough for the empty elements app.js writes (`<span class="x"></span>`);
  // anything else (the preview's SVG) is kept as text.
  set innerHTML(html) {
    this.children = [];
    this._text = "";
    this._html = html;
    const parts = [...html.matchAll(/<(\w+)(?:\s+class="([^"]*)")?\s*><\/\1>/g)];
    if (parts.map((m) => m[0]).join("") !== html) return;
    for (const [, tag, cls] of parts) {
      const child = new Element(tag);
      if (cls) child.className = cls;
      this.append(child);
    }
  }
  get innerHTML() { return this._html; }
  append(...nodes) {
    for (const node of nodes) {
      if (node.parent) node.remove();
      node.parent = this;
      this.children.push(node);
    }
  }
  replaceChildren(...nodes) {
    for (const child of this.children) child.parent = null;
    this.children = [];
    this._text = "";
    this.append(...nodes);
  }
  remove() {
    if (!this.parent) return;
    this.parent.children = this.parent.children.filter((c) => c !== this);
    this.parent = null;
  }
  setAttribute(name, value) { this.attributes.set(name, String(value)); }
  getAttribute(name) { return this.attributes.has(name) ? this.attributes.get(name) : null; }
  removeAttribute(name) { this.attributes.delete(name); }
  addEventListener(type, fn) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(fn);
  }
  dispatch(type) { (this.listeners.get(type) || []).forEach((fn) => fn({ target: this })); }
  // A browser fires no click on a disabled button.
  click() { if (!this.disabled) this.dispatch("click"); }
  matches(selector) {
    if (selector.startsWith(".")) {
      return selector.slice(1).split(".").every((c) => this.classList.contains(c));
    }
    return this.tagName === selector.toUpperCase();
  }
  querySelectorAll(selector) {
    const out = [];
    const walk = (node) => node.children.forEach((c) => {
      if (c.matches(selector)) out.push(c);
      walk(c);
    });
    walk(this);
    return out;
  }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  // A scenario places an element by setting its `rect`.
  getBoundingClientRect() { return this.rect || { top: 0, bottom: 0, height: 0 }; }
}

function makePage() {
  const byId = new Map();
  const document = {
    getElementById(id) {
      if (!byId.has(id)) byId.set(id, new Element("div", id));
      return byId.get(id);
    },
    created: [],
    createElement(tag) {
      const element = new Element(tag);
      document.created.push(element);
      return element;
    },
    body: new Element("body"),
    documentElement: new Element("html"),
  };
  document.getElementById("specimen").value = "Handgloves";
  document.documentElement.clientHeight = 800;
  return document;
}

// --- the stand-in worker ----------------------------------------------------

class FakeWorker {
  constructor() {
    this.sent = [];
    this.terminated = false;
    FakeWorker.last = this;
  }
  postMessage(msg) {
    if (this.terminated) throw new Error("posted to a terminated worker");
    this.sent.push(structuredClone(msg));
  }
  terminate() { this.terminated = true; }
}

// --- loading app.js ---------------------------------------------------------

function load() {
  const document = makePage();
  const frames = [];
  const listeners = [];
  const context = {
    document,
    Worker: FakeWorker,
    requestAnimationFrame: (fn) => frames.push(fn),
    setTimeout: () => 0,
    Blob: class { constructor(parts) { this.parts = parts; } },
    URL: { createObjectURL: () => "blob:x", revokeObjectURL() {} },
    console,
    structuredClone,
    addEventListener: (type, fn) => listeners.push([type, fn]),
    getComputedStyle: () => ({ paddingTop: "12px", paddingBottom: "16px" }),
  };
  context.window = context;
  vm.createContext(context);
  const source = readFileSync(APP, "utf8") +
    "\n;globalThis.__app = { state, els, settingsKey };";
  vm.runInContext(source, context, { filename: "app.js" });
  const worker = FakeWorker.last;
  const app = context.__app;
  const page = {
    app, worker, state: app.state, els: app.els,
    reply: (msg) => worker.onmessage({ data: msg }),
    // Run what app.js left for the next animation frame.
    frame() { while (frames.length) frames.shift()(); },
    sent: (type) => worker.sent.filter((m) => m.type === type),
    last(type) { const all = page.sent(type); return all[all.length - 1]; },
    status: () => app.els.status.textContent,
    // The glyph paths the preview shows (a path's d names the renderer that
    // drew it, see answerDraw).
    preview: () => app.els.canvas.innerHTML,
    // The last link app.js made to save a file with.
    saved: () => document.created.filter((e) => e.tagName === "A").pop(),
    root: document.documentElement,
    // The window's height changes to `height`.
    resize(height) {
      document.documentElement.clientHeight = height;
      listeners.filter(([type]) => type === "resize").forEach(([, fn]) => fn());
    },
  };
  return page;
}

// --- a style, as playground.describe gives it (cut down) --------------------

const STYLES = ["neutral-grotesque", "demo-contrast", "serif-slab"];

// As playground.renderers gives them (cut down): the standard ones the
// styles name first, then the showcase ones.  A style is offered its own
// standard renderer only.
const RENDERERS = [
  { name: "grotesque", label: "grotesque (standard)", tier: "standard",
    doc: "The standard renderer.", slower: null, options: [] },
  { name: "serif", label: "serif (standard)", tier: "standard",
    doc: "The serif renderer.", slower: null, options: [] },
  { name: "inline", label: "inline", tier: "showcase", doc: "A white line in every stroke.",
    slower: "about twice as long",
    options: [{ key: "inline_width", label: "Line width", kind: "range", value: 0.2,
                min: 0, max: 0.4, step: 0.01, unit: "of the stroke", doc: "" }] },
  { name: "handdrawn", label: "handdrawn", tier: "showcase", doc: "A marker pen.",
    slower: null,
    options: [{ key: "wobble", label: "Wobble", kind: "range", value: 0.7, min: 0, max: 1,
                step: 0.01, unit: "", doc: "" },
              { key: "seed", label: "Hand", kind: "seed", value: 0, min: -2147483648,
                max: 2147483647, step: 1, unit: "", doc: "" }] },
  { name: "stencil", label: "stencil", tier: "showcase", doc: "Counters cut open.",
    slower: null,
    options: [{ key: "bridge", label: "Bridge width", kind: "range", value: 0.45, min: 0.05,
                max: 1.5, step: 0.01, unit: "stems", doc: "" },
              { key: "bridges", label: "Bridges", kind: "choice", value: "both", unit: "",
                choices: [["both", "top and bottom"], ["top", "top only"], ["bottom", "bottom only"]],
                doc: "" }] },
];

function dial(path, value, min, max, step, extra = {}) {
  return { path, value, min, max, step, band: null, neutral: null, geared: null, ...extra };
}

// What playground.renderer_note says for a style written for serif under a
// showcase renderer (cut down to the renderers here).
const SERIFS_NOT_DRAWN = (renderer, how) =>
  `The ${renderer} renderer ${how}, so serif-slab's serifs are not drawn. ` +
  "Serif, the renderer serif-slab is written for, draws them.";

function described(style) {
  const knobs = [dial("playground.weight", 1, 0.4, 1.4, 0.01)];
  if (style === "demo-contrast") knobs.unshift(dial("axes.contrast", 0.5, 0, 1, 0.01));
  const own = style === "serif-slab" ? "serif" : "grotesque";
  const notes = { [own]: null };
  for (const r of RENDERERS.filter((r) => r.tier === "showcase")) {
    notes[r.name] = own !== "serif" ? null
      : SERIFS_NOT_DRAWN(r.name, r.name === "handdrawn"
        ? "draws its own strokes along the letters' centrelines"
        : "cuts into the grotesque letter");
  }
  return {
    style, renderer: own, notes, seed: 0,
    version: "test",
    knobs,
    groups: [{ kind: "metrics", label: "Vertical metrics",
               dials: [dial("metrics.x_height", 518, 362, 674, 2)] }],
  };
}

const METRICS = { upm: 1000, ascender: 750, descender: -250, x_height: 518, cap_height: 700 };

// Start the engine, read the default style, and answer its first draw.
function boot({ draw = true } = {}) {
  const page = load();
  page.reply({ type: "ready", styles: STYLES, renderers: RENDERERS, version: "test",
               seconds: 1 });
  const describe = page.last("describe");
  page.reply({ type: "described", id: describe.id, data: described(describe.style) });
  if (draw) answerDraw(page);
  return page;
}

// Answer the latest draw request, all of it or the first `count` characters,
// refusing the characters in `refuse`.
function answerDraw(page, { count = Infinity, refuse = "" } = {}) {
  const req = page.last("draw");
  assert.ok(req, "a draw was requested");
  const chars = req.chars.slice(0, count);
  for (const ch of chars) {
    const glyph = refuse.includes(ch)
      ? { char: ch, name: ch, error: "no room" }
      : { char: ch, name: ch, d: `M0 0L1 1Z ${req.renderer}`, advance: 500 };
    page.reply({ type: "glyph", id: req.id, metrics: METRICS, glyph });
  }
  if (count >= req.chars.length) {
    page.reply({ type: "drawn", id: req.id, count: chars.length - [...refuse].length,
                 seconds: 0.5, missing: [] });
  }
  return req;
}

function slide(page, path, value) {
  const { range } = page.state.inputs.get(path);
  range.value = String(value);
  range.dispatch("input");
}

function type(page, path, value) {
  const { number } = page.state.inputs.get(path);
  number.value = String(value);
  number.dispatch("change");
}

const busy = (button) => button.getAttribute("aria-disabled") === "true";

function pick(page, renderer) {
  page.els.renderer.value = renderer;
  page.els.renderer.dispatch("change");
}

// The controls of one option of the renderer drawing.
function control(page, key) {
  const input = page.state.optionInputs.get(key);
  assert.ok(input, `an option ${key} is shown`);
  return input;
}

function slideOption(page, key, value) {
  const [range] = control(page, key).controls;
  range.value = String(value);
  range.dispatch("input");
}

// --- scenarios --------------------------------------------------------------

// Click Surprise me and answer its first request with `params`.
function surprise(page, params) {
  page.els.surprise.click();
  const req = page.last("randomize");
  assert.equal(req.how, "surprise");
  assert.equal(req.strength, 1);
  page.reply({ type: "randomized", id: req.id, style: req.style, params });
  return req;
}

// The page asks for the same surprise again, eased: same seed and starting
// settings, half the strength.  Answer it with `params`.
function eased(page, first, strength, params) {
  const req = page.last("randomize");
  assert.notEqual(req.id, first.id, "a second request was sent");
  assert.equal(req.how, "surprise");
  assert.equal(req.seed, first.seed);
  assert.deepEqual(req.params, first.params);
  assert.equal(req.strength, strength);
  if (params) page.reply({ type: "randomized", id: req.id, style: req.style, params });
  return req;
}

const scenarios = {
  // A surprise the engine partly refuses is asked for again half as far
  // from the style, and the status line speaks once, at the end.
  a_refused_surprise_is_eased_back_until_every_glyph_draws() {
    const page = boot();
    const { els, state } = page;
    const writes = els.status.writes.length;
    const first = surprise(page, { "metrics.x_height": 640, "playground.weight": 1.3 });
    assert.ok(busy(els.surprise), "busy while the surprise is settled");
    answerDraw(page, { refuse: "g" });
    eased(page, first, 0.5, { "metrics.x_height": 580, "playground.weight": 1.16 });
    assert.deepEqual({ ...state.params }, { "metrics.x_height": 580, "playground.weight": 1.16 });
    assert.ok(busy(els.surprise));
    answerDraw(page);
    assert.ok(!busy(els.surprise) && !busy(els.nudge));
    assert.equal(page.status(), "10 glyphs drawn; the surprise was eased back toward " +
                 "the style so that every glyph draws.");
    assert.ok(els.problems.hidden, "nothing is left to list");
    assert.deepEqual(els.status.writes.slice(writes),
                     ["Picking new settings…", page.status()], "two writes, one result");
    assert.equal(page.sent("randomize").length, 2);
  },

  // A surprise that draws at once is shown as any draw is, and not eased.
  a_surprise_that_draws_is_not_eased() {
    const page = boot();
    surprise(page, { "metrics.x_height": 600 });
    answerDraw(page);
    assert.equal(page.sent("randomize").length, 1);
    assert.equal(page.status(), "10 glyphs drawn.");
    assert.ok(!busy(page.els.surprise));
  },

  // Refused three times: eased twice, then what is left is shown and listed.
  a_surprise_refused_after_two_easings_lists_what_is_left() {
    const page = boot();
    const { els } = page;
    const writes = els.status.writes.length;
    const first = surprise(page, { "metrics.x_height": 640 });
    answerDraw(page, { refuse: "gd" });
    eased(page, first, 0.5, { "metrics.x_height": 600 });
    answerDraw(page, { refuse: "gd" });
    eased(page, first, 0.25, { "metrics.x_height": 560 });
    answerDraw(page, { refuse: "g" });
    assert.equal(page.sent("randomize").length, 3, "no third easing");
    assert.ok(!busy(els.surprise));
    assert.equal(page.status(), "9 glyphs drawn; eased back toward the style twice, " +
                 "but 1 still could not be drawn (listed below).");
    assert.equal(els.problems.hidden, false);
    assert.match(els.problems.textContent, /“g” cannot be drawn/);
    assert.equal(els.status.writes.length - writes, 2);
  },

  // Settings the eased request comes back with that are drawn already
  // settle at once, with no draw.
  an_eased_surprise_already_drawn_settles_without_a_draw() {
    const page = boot();
    slide(page, "metrics.x_height", 600);
    page.frame();
    answerDraw(page);
    page.els.reset.click();
    const first = surprise(page, { "metrics.x_height": 640 });
    answerDraw(page, { refuse: "o" });
    const draws = page.sent("draw").length;
    eased(page, first, 0.5, { "metrics.x_height": 600 });
    assert.equal(page.sent("draw").length, draws, "600 was drawn already");
    assert.equal(page.status(), "10 glyphs drawn; the surprise was eased back toward " +
                 "the style so that every glyph draws.");
    assert.ok(!busy(page.els.surprise));
  },

  // The visitor's own change wins over an easing: made while the eased
  // settings are awaited, or while they are being drawn.
  a_change_during_the_easing_cancels_it() {
    for (const when of ["awaited", "drawing"]) {
      for (const change of [
        (page) => slide(page, "metrics.x_height", 500),
        (page) => page.els.reset.click(),
      ]) {
        const page = boot();
        const { els, state } = page;
        const first = surprise(page, { "metrics.x_height": 640 });
        answerDraw(page, { refuse: "g" });
        const second = eased(page, first, 0.5, when === "drawing"
          ? { "metrics.x_height": 600 } : null);
        change(page);
        page.frame();
        const mine = { ...state.params };
        assert.ok(!busy(els.surprise), when);
        assert.equal(state.surprise, null);
        if (when === "awaited") {
          page.reply({ type: "randomized", id: second.id, style: "neutral-grotesque",
                       params: { "metrics.x_height": 600 } });
          assert.deepEqual({ ...state.params }, mine, "the eased settings are dropped");
        }
        // whatever the draw now running refuses, nothing more is asked for
        answerDraw(page, { refuse: "g" });
        assert.equal(page.sent("randomize").length, 2, when);
        assert.match(page.status(), /^(Drew|\d+ glyphs drawn)/, when);
        assert.doesNotMatch(page.status(), /eased/);
      }
    }
  },

  // A renderer picked, or a style chosen, during the easing ends it; the
  // renderer's own draw is announced as usual.
  a_renderer_or_style_switch_during_the_easing_ends_it() {
    let page = boot();
    let first = surprise(page, { "metrics.x_height": 640 });
    answerDraw(page, { refuse: "g" });
    const second = eased(page, first, 0.5);
    pick(page, "stencil");
    assert.ok(!busy(page.els.surprise));
    page.reply({ type: "randomized", id: second.id, style: "neutral-grotesque",
                 params: { "metrics.x_height": 600 } });
    assert.deepEqual({ ...page.state.params }, { "metrics.x_height": 640 },
                     "the stencil draws the surprise as it came");
    assert.equal(page.last("draw").renderer, "stencil");
    answerDraw(page, { refuse: "g" });
    assert.equal(page.sent("randomize").length, 2, "and is not eased again");
    assert.match(page.status(), /^Drew 9 glyphs.*1 could not be drawn/);

    // a showcase renderer's refusal eases a surprise like any other
    first = surprise(page, { "metrics.x_height": 620 });
    answerDraw(page, { refuse: "a" });
    eased(page, first, 0.5, { "metrics.x_height": 570 });
    assert.equal(page.last("draw").renderer, "stencil");
    answerDraw(page);
    assert.match(page.status(), /eased back toward the style/);

    page = boot();
    first = surprise(page, { "metrics.x_height": 640 });
    answerDraw(page, { refuse: "g" });
    eased(page, first, 0.5, { "metrics.x_height": 600 });
    page.els.style.value = "demo-contrast";
    page.els.style.dispatch("change");
    answerDraw(page, { refuse: "g" });                // the old style's draw ends
    assert.equal(page.sent("randomize").length, 2);
    assert.match(page.status(), /^Reading the dials/);
    page.reply({ type: "described", id: page.last("describe").id,
                 data: described("demo-contrast") });
    assert.ok(!busy(page.els.surprise));
    assert.deepEqual(page.last("draw").params, {});
    answerDraw(page);
    assert.match(page.status(), /^Drew 10 glyphs/);
  },

  // The worker dying mid-easing leaves nothing busy and asks for nothing.
  a_dead_worker_during_the_easing_leaves_nothing_busy() {
    const page = boot();
    const first = surprise(page, { "metrics.x_height": 640 });
    answerDraw(page, { refuse: "g" });
    eased(page, first, 0.5, { "metrics.x_height": 600 });
    page.worker.onerror({ message: "out of memory" });
    assert.equal(page.state.surprise, null);
    assert.ok(page.els.surprise.disabled);
    assert.equal(page.els.surprise.getAttribute("aria-disabled"), "false");
    assert.equal(page.status(),
                 "The engine stopped: out of memory. Reload the page to start it again.");
  },

  // A failed eased request is said like any failed randomize.
  a_failed_easing_says_so_and_frees_the_buttons() {
    const page = boot();
    const first = surprise(page, { "metrics.x_height": 640 });
    answerDraw(page, { refuse: "g" });
    const second = eased(page, first, 0.5);
    page.reply({ type: "error", id: second.id, request: "randomize", message: "boom" });
    assert.equal(page.state.surprise, null);
    assert.ok(!busy(page.els.surprise));
    assert.equal(page.status(), "New settings could not be picked: boom.");
  },

  // a Reset made while a nudge waits behind a font build wins.
  reset_cancels_a_pending_randomize() {
    const page = boot();
    const { els, state } = page;
    slide(page, "metrics.x_height", 600);
    page.frame();
    answerDraw(page);
    els.build.click();
    els.nudge.click();
    const nudge = page.last("randomize");
    assert.equal(nudge.how, "nudge");
    assert.ok(busy(els.nudge));
    assert.equal(page.status(), "Nudging the dials…");
    els.reset.click();
    assert.deepEqual({ ...state.params }, {});
    assert.ok(!busy(els.nudge) && !busy(els.surprise), "the buttons are free again");
    assert.notEqual(page.status(), "Nudging the dials…");
    // the build ends, then the nudge's answer comes
    page.reply({ type: "font", id: page.last("font").id, bytes: new ArrayBuffer(4),
                 omitted: [], seconds: 10 });
    page.reply({ type: "randomized", id: nudge.id, style: "neutral-grotesque",
                 params: { "metrics.x_height": 400, "playground.weight": 1.2 } });
    assert.deepEqual({ ...state.params }, {}, "the late answer is dropped");
    assert.equal(state.inputs.get("metrics.x_height").range.value, 518);
    assert.equal(state.inputs.get("playground.weight").number.value, "1.00");
    assert.ok(!busy(els.nudge));
    assert.ok(els.reset.disabled, "nothing left to reset");
  },

  // so does a slider, a knob or a number typed in.
  a_dial_moved_while_waiting_cancels_a_pending_randomize() {
    for (const move of [
      (page) => slide(page, "metrics.x_height", 600),
      (page) => slide(page, "playground.weight", 1.1),
      (page) => type(page, "metrics.x_height", 600),
    ]) {
      const page = boot();
      const { els, state } = page;
      els.surprise.click();
      const req = page.last("randomize");
      assert.equal(page.status(), "Picking new settings…");
      move(page);
      const mine = { ...state.params };
      assert.equal(Object.keys(mine).length, 1);
      assert.ok(!busy(els.surprise));
      page.frame();
      assert.equal(page.status(), "Drawing…", "the status follows the change");
      page.reply({ type: "randomized", id: req.id, style: "neutral-grotesque",
                   params: { "metrics.x_height": 400, "playground.weight": 0.6 } });
      assert.deepEqual({ ...state.params }, mine);
      assert.deepEqual(page.last("draw").params, mine);
    }
  },

  // An answer nothing overtook is applied, and drawn once.
  an_answer_nothing_overtook_is_applied() {
    const page = boot();
    page.els.nudge.click();
    const req = page.last("randomize");
    const before = page.sent("draw").length;
    page.reply({ type: "randomized", id: req.id, style: "neutral-grotesque",
                 params: { "metrics.x_height": 530 } });
    assert.deepEqual({ ...page.state.params }, { "metrics.x_height": 530 });
    assert.equal(page.sent("draw").length, before + 1);
    assert.ok(!busy(page.els.nudge));
    assert.equal(page.status(), "Drawing…");
  },

  // the old style's controls take no input once another is chosen.
  a_dial_moved_during_a_style_switch_is_not_kept() {
    const page = boot();
    const { els, state } = page;
    const old = state.inputs.get("metrics.x_height");
    els.style.value = "demo-contrast";
    els.style.dispatch("change");
    assert.equal(page.last("describe").style, "demo-contrast");
    assert.ok(old.range.disabled && old.number.disabled, "the old controls are disabled");
    old.range.value = "600";
    old.range.dispatch("input");               // were it to fire anyway
    old.number.value = "600";
    old.number.dispatch("change");
    assert.deepEqual({ ...state.params }, {});
    assert.ok(els.nudge.disabled && els.reset.disabled);
    page.reply({ type: "described", id: page.last("describe").id,
                 data: described("demo-contrast") });
    assert.deepEqual({ ...state.params }, {});
    assert.deepEqual(page.last("draw").params, {});
    assert.equal(page.last("draw").style, "demo-contrast");
    assert.ok(state.inputs.has("axes.contrast"));
    assert.ok(!state.inputs.get("metrics.x_height").range.disabled);
  },

  // A draw that ends after the visitor went back to settings already drawn
  // leaves the status line describing what is shown.
  a_draw_for_settings_since_left_does_not_set_the_status() {
    const page = boot();
    slide(page, "metrics.x_height", 600);
    page.frame();
    assert.equal(page.status(), "Drawing…");
    page.els.reset.click();                    // back to the style: drawn already
    assert.equal(page.status(), "10 glyphs drawn.");
    answerDraw(page);                          // the draw for 600 ends
    assert.equal(page.status(), "10 glyphs drawn.");
  },

  // settings already drawn leave no "Nudging…" behind.
  the_status_settles_when_nothing_is_left_to_draw() {
    const page = boot();
    const { els } = page;
    els.nudge.click();
    const req = page.last("randomize");
    const before = page.sent("draw").length;
    // the nudge brought every dial back to the style's own: drawn already
    page.reply({ type: "randomized", id: req.id, style: "neutral-grotesque", params: {} });
    assert.equal(page.sent("draw").length, before, "nothing new to draw");
    assert.equal(page.status(), "10 glyphs drawn.");
    // an empty specimen, and characters the engine lacks
    els.specimen.value = "";
    els.surprise.click();
    page.reply({ type: "randomized", id: page.last("randomize").id,
                 style: "neutral-grotesque", params: {} });
    assert.equal(page.status(), "Type some text to see it drawn.");
    els.specimen.value = "€";
    page.state.missing.add("€");
    els.nudge.click();
    page.reply({ type: "randomized", id: page.last("randomize").id,
                 style: "neutral-grotesque", params: {} });
    assert.equal(page.status(), "None of these characters is in the character set.");
  },

  // nor does a style switch back to one already drawn.
  the_status_settles_after_a_style_read_with_nothing_to_draw() {
    const page = boot();
    page.els.style.value = "neutral-grotesque";
    page.els.style.dispatch("change");
    assert.match(page.status(), /^Reading the dials/);
    page.reply({ type: "described", id: page.last("describe").id,
                 data: described("neutral-grotesque") });
    assert.equal(page.status(), "10 glyphs drawn.");
  },

  // a randomize that fails still stopped the draw it overtook.
  a_failed_randomize_redraws_what_it_interrupted() {
    const page = boot({ draw: false });
    const first = answerDraw(page, { count: 3 });  // Han drawn, the rest not
    page.els.nudge.click();
    const req = page.last("randomize");
    const before = page.sent("draw").length;
    page.reply({ type: "error", id: req.id, request: "randomize", message: "boom" });
    const again = page.sent("draw");
    assert.equal(again.length, before + 1, "a draw is asked for again");
    assert.deepEqual(again[again.length - 1].chars, first.chars.slice(3));
    assert.deepEqual(again[again.length - 1].params, {});
    assert.equal(page.status(), "New settings could not be picked: boom.");
    assert.ok(!busy(page.els.nudge));
  },

  // when the worker dies, everything that would ask it says so.
  a_dead_worker_leaves_nothing_busy_or_clickable() {
    const page = boot();
    const { els, worker } = page;
    els.build.click();
    els.nudge.click();
    assert.ok(els.build.disabled && busy(els.nudge));
    worker.onerror({ message: "out of memory" });
    assert.ok(worker.terminated);
    for (const button of [els.nudge, els.surprise]) {
      assert.ok(button.disabled, button.id);
      assert.equal(button.getAttribute("aria-disabled"), "false", button.id);
    }
    assert.ok(els.build.disabled && !els.build.classList.contains("busy"));
    assert.equal(els.build.getAttribute("aria-busy"), "false");
    assert.match(els.buildNote.textContent, /could not be built/);
    assert.ok(els.style.disabled && els.reset.disabled);
    assert.ok(els.renderer.disabled, "the renderer menu too");
    assert.ok(page.state.inputs.get("metrics.x_height").range.disabled);
    assert.equal(page.status(),
                 "The engine stopped: out of memory. Reload the page to start it again.");
    els.nudge.click();
    els.build.click();                         // disabled: no click, no post
  },

  // nor any control of the renderer.
  a_dead_worker_leaves_no_renderer_control_live() {
    const page = boot();
    pick(page, "handdrawn");
    const controls = [...page.state.optionInputs.values()].flatMap((input) => input.controls);
    assert.equal(controls.length, 4);
    page.worker.onerror({ message: "out of memory" });
    assert.ok(page.els.renderer.disabled);
    for (const c of controls) assert.ok(c.disabled, c.tagName);
    const sent = page.worker.sent.length;
    controls[3].click();                       // Another hand: disabled, no post
    pick(page, "stencil");                     // were the menu to fire anyway
    assert.equal(page.worker.sent.length, sent);
    assert.equal(page.state.renderer, "handdrawn");
  },

  a_worker_that_never_starts_says_so() {
    const page = load();
    page.reply({ type: "fatal", message: "no network" });
    assert.equal(page.status(),
                 "The engine could not start: no network. Reload the page to start it again.");
    assert.ok(page.worker.terminated && page.els.nudge.disabled && page.els.build.disabled);
  },

  // On a wide screen the whole stage column sticks only while it fits in the
  // window; otherwise the preview alone does (style.css, .stage-fits).
  the_whole_stage_sticks_only_when_it_fits() {
    const page = boot();
    const { els, root } = page;
    els.specimenField.rect = { top: 100, bottom: 160 };
    els.stageFoot.rect = { top: 500, bottom: 640 };   // 540 tall, 568 padded
    page.resize(600);
    assert.ok(root.classList.contains("stage-fits"));
    page.resize(567);
    assert.ok(!root.classList.contains("stage-fits"));
    page.resize(568);
    assert.ok(root.classList.contains("stage-fits"), "exactly the window's height fits");
    els.stageFoot.rect = { top: 560, bottom: 700 };   // a list of problems appeared
    page.resize(568);
    assert.ok(!root.classList.contains("stage-fits"));
  },

  // The renderer is a second choice: the draw uses it and its options, a
  // showcase renderer says it is not scored, its options appear only while it
  // draws, and going back to a renderer reuses what it drew.
  a_renderer_draws_with_its_options_and_switching_back_reuses_its_glyphs() {
    const page = boot();
    const { els, state } = page;
    assert.equal(state.renderer, "grotesque");
    // both menus name what they offer
    assert.deepEqual(els.style.children.map((o) => [o.value, o.textContent]),
                     STYLES.map((s) => [s, s]));
    assert.deepEqual(els.renderer.children.map((o) => [o.value, o.textContent]),
                     RENDERERS.filter((r) => r.name !== "serif")
                       .map((r) => [r.name, r.label]));
    assert.ok(els.rendererOptions.hidden, "the standard renderer has no options");
    assert.equal(page.last("draw").renderer, "grotesque");
    pick(page, "stencil");
    let req = page.last("draw");
    assert.equal(req.renderer, "stencil");
    assert.deepEqual(req.options, {});
    assert.deepEqual(req.chars, [..."Handgloves"], "every glyph again");
    assert.equal(els.rendererOptions.hidden, false);
    assert.equal(els.optionsLabel.textContent, "stencil options");
    assert.match(els.rendererHint.textContent, /not scored against the reference typefaces/);
    assert.ok(!page.preview().includes("grotesque"), "no grotesque glyph stands in");
    answerDraw(page);
    assert.match(page.preview(), /stencil/);
    slideOption(page, "bridge", 0.8);
    assert.ok(!els.reset.disabled, "a moved option can be reset");
    page.frame();
    req = page.last("draw");
    assert.deepEqual(req.options, { bridge: 0.8 });
    assert.equal(req.renderer, "stencil");
    // until it is drawn, the stencil glyphs at the old bridge stand in
    assert.match(page.preview(), /stencil/);
    answerDraw(page);
    const choice = control(page, "bridges").controls[0];
    choice.value = "top";
    choice.dispatch("change");
    page.frame();
    assert.deepEqual(page.last("draw").options, { bridge: 0.8, bridges: "top" });
    answerDraw(page);
    const sent = page.sent("draw").length;
    pick(page, "grotesque");
    assert.equal(page.sent("draw").length, sent, "grotesque was drawn already");
    assert.ok(els.rendererOptions.hidden);
    assert.ok(els.reset.disabled, "grotesque has nothing moved");
    assert.match(page.preview(), /grotesque/);
    assert.ok(!page.preview().includes("stencil"));
    assert.equal(page.status(), "10 glyphs drawn.");
    pick(page, "stencil");
    assert.equal(page.sent("draw").length, sent, "and so was the stencil, as it was left");
    assert.equal(control(page, "bridge").controls[0].value, 0.8);
    assert.equal(control(page, "bridges").controls[0].value, "top");
    assert.ok(control(page, "bridge").row.classList.contains("moved"));
    assert.ok(!els.reset.disabled);
  },

  // A draw still running for the renderer just left fills that renderer's
  // cache, never the preview, and its end says nothing.
  a_renderer_switch_while_a_draw_is_in_flight() {
    const page = boot({ draw: false });
    const old = answerDraw(page, { count: 3 });          // H, a, n
    assert.match(page.preview(), /grotesque/);
    pick(page, "inline");
    assert.ok(!page.preview().includes("grotesque"), "the grotesque H, a, n are gone");
    assert.equal(page.status(), "Drawing…");
    // the rest of the old draw arrives late
    for (const ch of old.chars.slice(3)) {
      page.reply({ type: "glyph", id: old.id, metrics: METRICS,
                   glyph: { char: ch, name: ch, d: "M0 0 grotesque", advance: 500 } });
    }
    page.reply({ type: "drawn", id: old.id, count: 9, seconds: 1, missing: [] });
    assert.ok(!page.preview().includes("grotesque"));
    assert.equal(page.status(), "Drawing…");
    answerDraw(page);
    assert.match(page.status(), /^Drew 10 glyphs/);
    assert.match(page.preview(), /inline/);
    // the late glyphs were kept for grotesque: going back draws nothing
    const sent = page.sent("draw").length;
    pick(page, "grotesque");
    assert.equal(page.sent("draw").length, sent);
    assert.ok(!page.preview().includes("inline"));
  },

  // A renderer picked while new settings are awaited wins, as a dial does.
  a_renderer_switch_cancels_a_pending_randomize() {
    const page = boot();
    const { els, state } = page;
    els.surprise.click();
    const req = page.last("randomize");
    pick(page, "handdrawn");
    assert.ok(!busy(els.surprise));
    assert.equal(page.status(), "Drawing…");
    page.reply({ type: "randomized", id: req.id, style: "neutral-grotesque",
                 params: { "metrics.x_height": 400 } });
    assert.deepEqual({ ...state.params }, {}, "the late settings are dropped");
    assert.equal(page.last("draw").renderer, "handdrawn");
    assert.deepEqual(page.last("draw").params, {});
    // and new settings asked for under a showcase renderer are drawn by it
    answerDraw(page);
    els.nudge.click();
    page.reply({ type: "randomized", id: page.last("randomize").id,
                 style: "neutral-grotesque", params: { "metrics.x_height": 530 } });
    assert.equal(page.last("draw").renderer, "handdrawn");
    assert.deepEqual(page.last("draw").params, { "metrics.x_height": 530 });
    assert.deepEqual(page.last("draw").options, {}, "a nudge leaves the options alone");
  },

  // Reset brings back the style's dials and the renderer's own options; the
  // renderer stays chosen.
  reset_restores_the_options_and_keeps_the_renderer() {
    const page = boot();
    const { els, state } = page;
    pick(page, "inline");
    answerDraw(page);
    slideOption(page, "inline_width", 0.3);
    slide(page, "metrics.x_height", 600);
    page.frame();
    answerDraw(page);
    els.reset.click();
    assert.equal(state.renderer, "inline");
    assert.deepEqual({ ...state.params }, {});
    assert.deepEqual({ ...state.options.get("inline") }, {});
    const width = control(page, "inline_width");
    assert.equal(width.controls[0].value, 0.2);
    assert.equal(width.controls[1].value, "0.20");
    assert.ok(!width.row.classList.contains("moved"));
    assert.ok(els.reset.disabled);
    assert.equal(page.status(), "10 glyphs drawn.", "inline at its defaults was drawn already");
  },

  // A style switch keeps the renderer and its options; the old renderer's
  // option rows, like the old style's dials, take no input once left.
  a_style_switch_keeps_the_renderer_and_its_options() {
    const page = boot();
    const { els, state } = page;
    pick(page, "handdrawn");
    answerDraw(page);
    const [seed, another] = control(page, "seed").controls;
    another.click();
    assert.equal(seed.value, "1");
    seed.value = "41.7";
    seed.dispatch("change");
    assert.equal(seed.value, "41", "a hand is a whole number");
    page.frame();
    assert.deepEqual(page.last("draw").options, { seed: 41 });
    els.style.value = "demo-contrast";
    els.style.dispatch("change");
    assert.ok(els.reset.disabled, "nothing to reset while the dials are read");
    page.reply({ type: "described", id: page.last("describe").id,
                 data: described("demo-contrast") });
    const req = page.last("draw");
    assert.equal(req.style, "demo-contrast");
    assert.equal(req.renderer, "handdrawn");
    assert.deepEqual(req.options, { seed: 41 });
    assert.ok(!els.reset.disabled, "the hand can be reset");
    // the handdrawn rows take nothing once another renderer draws
    const wobble = control(page, "wobble").controls[0];
    pick(page, "stencil");
    wobble.value = "0.1";
    wobble.dispatch("input");
    another.click();
    assert.deepEqual({ ...state.options.get("handdrawn") }, { seed: 41 });
    assert.deepEqual({ ...state.options.get("stencil") }, {});
  },

  // Each style is drawn by its own standard renderer, and offered only that
  // one beside the showcase ones; a showcase renderer stays chosen across a
  // style switch, a standard one moves to the new style's own.
  a_style_is_drawn_by_its_own_renderer() {
    const page = boot();
    const { els, state } = page;
    const switchTo = (style) => {
      els.style.value = style;
      els.style.dispatch("change");
      page.reply({ type: "described", id: page.last("describe").id,
                   data: described(style) });
    };
    const menu = () => els.renderer.children.map((o) => o.value);
    const showcase = RENDERERS.filter((r) => r.tier === "showcase").map((r) => r.name);
    assert.deepEqual(menu(), ["grotesque", ...showcase]);
    switchTo("serif-slab");
    assert.equal(state.renderer, "serif");
    assert.equal(els.renderer.value, "serif");
    assert.deepEqual(menu(), ["serif", ...showcase], "grotesque is not offered");
    let req = page.last("draw");
    assert.equal(req.style, "serif-slab");
    assert.equal(req.renderer, "serif");
    assert.ok(els.rendererOptions.hidden, "the serif renderer has no options");
    assert.ok(!page.preview().includes("grotesque"), "no grotesque glyph stands in");
    answerDraw(page);
    assert.match(page.preview(), /serif/);
    pick(page, "stencil");
    assert.equal(page.last("draw").renderer, "stencil");
    answerDraw(page);
    switchTo("neutral-grotesque");
    assert.equal(state.renderer, "stencil", "a showcase renderer stays chosen");
    assert.deepEqual(menu(), ["grotesque", ...showcase]);
    answerDraw(page);
    pick(page, "grotesque");
    const sent = page.sent("draw").length;
    switchTo("serif-slab");
    assert.equal(state.renderer, "serif", "a standard renderer moves to the style's own");
    assert.equal(page.sent("draw").length, sent, "the slab under serif was drawn already");
    assert.match(page.preview(), /serif/);
    els.build.click();
    assert.equal(page.last("font").renderer, "serif");
  },

  // A style written for serif under a showcase renderer says, beside the
  // drawing, that its serifs are not drawn and which renderer draws them;
  // under its own renderer, and for a sans style, nothing is said.
  a_showcase_renderer_says_what_it_does_not_draw_of_the_style() {
    const page = boot();
    const { els } = page;
    for (const name of ["inline", "stencil"]) {
      pick(page, name);
      assert.ok(els.drawnNote.hidden, `${name} on a sans style draws it as selected`);
    }
    pick(page, "grotesque");
    els.style.value = "serif-slab";
    els.style.dispatch("change");
    page.reply({ type: "described", id: page.last("describe").id,
                 data: described("serif-slab") });
    for (const [name, how] of [["stencil", "cuts into the grotesque letter"],
                               ["inline", "cuts into the grotesque letter"],
                               ["handdrawn", "draws its own strokes along the letters' centrelines"]]) {
      pick(page, name);
      assert.equal(els.drawnNote.hidden, false, name);
      assert.equal(els.drawnNote.textContent, SERIFS_NOT_DRAWN(name, how));
    }
    pick(page, "serif");
    assert.ok(els.drawnNote.hidden, "its own renderer draws it as selected");
    assert.equal(els.drawnNote.textContent, "");
  },

  // A style switch says what draws the new style: a standard renderer moved
  // to the new style's own, and why; a showcase one kept, and that it was.
  a_style_switch_says_which_renderer_draws_and_why() {
    const page = boot();
    const { els } = page;
    const switchTo = (style) => {
      els.style.value = style;
      els.style.dispatch("change");
      page.reply({ type: "described", id: page.last("describe").id,
                   data: described(style) });
    };
    assert.ok(els.drawnNote.hidden, "nothing to say at the start");
    switchTo("serif-slab");
    assert.equal(els.drawnNote.textContent,
                 "Drawn with serif, the renderer serif-slab is written for: " +
                 "grotesque draws only the styles written for it.");
    pick(page, "serif");
    assert.ok(els.drawnNote.hidden, "picked by hand, nothing is left to explain");
    pick(page, "stencil");
    switchTo("neutral-grotesque");
    assert.equal(els.drawnNote.textContent,
                 "Still drawn with stencil, picked before the style changed.");
    switchTo("serif-slab");
    assert.equal(els.drawnNote.textContent,
                 "Still drawn with stencil, picked before the style changed. " +
                 SERIFS_NOT_DRAWN("stencil", "cuts into the grotesque letter"));
  },

  // A glyph the engine cannot draw is listed with the reason and with what
  // the preview shows in its place: its last drawing, dimmed, or a gap.
  a_refused_glyph_says_what_stands_in_its_place() {
    const page = boot();
    const { els } = page;
    slide(page, "playground.weight", 1.3);
    page.frame();
    answerDraw(page, { refuse: "g" });
    assert.equal(els.problems.textContent,
                 "“g” cannot be drawn with these settings: no room; its last " +
                 "drawing is shown dimmed in its place.");
    assert.match(page.preview(), /class="glyph failed"/);
    pick(page, "inline");
    answerDraw(page, { refuse: "g" });
    assert.equal(els.problems.textContent,
                 "“g” cannot be drawn with these settings: no room; left as a gap.");
  },

  // A glyph a showcase renderer refuses is listed like any other refusal.
  a_showcase_refusal_is_listed() {
    const page = boot();
    pick(page, "inline");
    answerDraw(page, { refuse: "g" });
    assert.equal(page.status(),
                 "Drew 9 glyphs in 0.50 s; 1 could not be drawn at these settings (listed below).");
    assert.match(page.els.problems.textContent, /“g” cannot be drawn/);
    // grotesque drew g: its g does not stand in for the refused one
    assert.ok(!page.preview().includes("grotesque"));
  },

  // The font is built by the renderer drawing, with its options, saved under
  // the name the worker gives, and a slower renderer says so.
  a_font_is_built_by_the_renderer_drawing() {
    const page = boot();
    const { els } = page;
    assert.equal(els.buildNote.textContent, "A full build takes about ten seconds or more.");
    pick(page, "inline");
    assert.match(els.buildNote.textContent, /With the inline renderer it takes about twice as long\./);
    answerDraw(page);
    slideOption(page, "inline_width", 0.25);
    els.build.click();
    const req = page.last("font");
    assert.equal(req.renderer, "inline");
    assert.deepEqual(req.options, { inline_width: 0.25 });
    assert.match(els.buildNote.textContent, /takes about twice as long as the standard one/);
    pick(page, "grotesque");                  // while it builds: the note stays
    assert.match(els.buildNote.textContent, /twice as long/);
    page.reply({ type: "font", id: req.id, bytes: new ArrayBuffer(4), omitted: [],
                 file: "PheneType-neutral-grotesque-inline-custom.otf", seconds: 20 });
    assert.equal(page.saved().download, "PheneType-neutral-grotesque-inline-custom.otf");
    assert.equal(els.buildNote.textContent, "Built in 20.0 s.");
  },

  // A slider the style's limit narrowed says so beside it; one it did not
  // says nothing more.
  a_slider_narrowed_by_its_style_says_so() {
    const page = load();
    page.reply({ type: "ready", styles: STYLES, renderers: RENDERERS, version: "test",
                 seconds: 1 });
    const describe = page.last("describe");
    const data = described(describe.style);
    const limit = "This range stops where a letter's side could no longer hold " +
      "the space asked for, with this style's other spacing settings.";
    data.groups.push({ kind: "spacing", label: "Spacing", dials: [
      dial("spacing.depth", 0.15, 0.1405, 0.195, 0.0005, { limit }),
      dial("spacing.word_space", 0.2499, 0.1745, 0.325, 0.0005)] });
    page.reply({ type: "described", id: describe.id, data });
    const narrowed = page.state.inputs.get("spacing.depth");
    assert.equal(narrowed.range.min, 0.1405);
    const said = narrowed.row.querySelectorAll(".limit");
    assert.equal(said.length, 1);
    assert.equal(said[0].textContent, limit);
    const plain = page.state.inputs.get("spacing.word_space");
    assert.equal(plain.row.querySelectorAll(".limit").length, 0);
  },

  // Refusals are counted in the status line, which is announced; the list
  // that names them is not live.
  refused_glyphs_are_announced() {
    const page = boot({ draw: false });
    answerDraw(page, { refuse: "g" });
    assert.equal(page.status(),
                 "Drew 9 glyphs in 0.50 s; 1 could not be drawn at these settings (listed below).");
    assert.equal(page.els.problems.hidden, false);
    assert.match(page.els.problems.textContent, /“g” cannot be drawn/);
    // a nudge whose settings the engine partly refuses says so when drawn
    // (a surprise is eased back first: see the easing scenarios)
    page.els.nudge.click();
    page.reply({ type: "randomized", id: page.last("randomize").id,
                 style: "neutral-grotesque", params: { "metrics.x_height": 640 } });
    answerDraw(page, { refuse: "go" });
    assert.match(page.status(), /; 2 could not be drawn at these settings/);
    // back at settings already drawn, the count is still given
    page.els.reset.click();
    assert.equal(page.status(),
                 "9 glyphs drawn; 1 could not be drawn at these settings (listed below).");
    // and a draw with no refusal says nothing about them
    slide(page, "metrics.x_height", 600);
    page.frame();
    answerDraw(page);
    assert.equal(page.status(), "Drew 10 glyphs in 0.50 s.");
  },
};

const name = process.argv[2];
if (name === "--list") {
  console.log(Object.keys(scenarios).join("\n"));
} else if (!scenarios[name]) {
  console.error(`no scenario ${name}; the scenarios are:\n  ${Object.keys(scenarios).join("\n  ")}`);
  process.exit(2);
} else {
  scenarios[name]();
  console.log("ok");
}
