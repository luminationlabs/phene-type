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
  }
  get className() { return [...this.classList.set].join(" "); }
  set className(text) { this.classList.set = new Set(text.split(/\s+/).filter(Boolean)); }
  get firstChild() { return this.children[0] || null; }
  get textContent() { return this._text + this.children.map((c) => c.textContent).join(""); }
  set textContent(text) { this.children = []; this._text = String(text); }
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
    createElement: (tag) => new Element(tag),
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

const STYLES = ["neutral-grotesque", "demo-contrast"];

function dial(path, value, min, max, step, extra = {}) {
  return { path, value, min, max, step, band: null, neutral: null, geared: null, ...extra };
}

function described(style) {
  const knobs = [dial("playground.weight", 1, 0.4, 1.4, 0.01)];
  if (style === "demo-contrast") knobs.unshift(dial("axes.contrast", 0.5, 0, 1, 0.01));
  return {
    style, renderer: "grotesque", seed: 0, version: "test",
    knobs,
    groups: [{ kind: "metrics", label: "Vertical metrics",
               dials: [dial("metrics.x_height", 518, 362, 674, 2)] }],
  };
}

const METRICS = { upm: 1000, ascender: 750, descender: -250, x_height: 518, cap_height: 700 };

// Start the engine, read the default style, and answer its first draw.
function boot({ draw = true } = {}) {
  const page = load();
  page.reply({ type: "ready", styles: STYLES, version: "test", seconds: 1 });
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
      : { char: ch, name: ch, d: "M0 0L1 1Z", advance: 500 };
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

// --- scenarios --------------------------------------------------------------

const scenarios = {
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
    assert.ok(page.state.inputs.get("metrics.x_height").range.disabled);
    assert.equal(page.status(),
                 "The engine stopped: out of memory. Reload the page to start it again.");
    els.nudge.click();
    els.build.click();                         // disabled: no click, no post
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

  // Refusals are counted in the status line, which is announced; the list
  // that names them is not live.
  refused_glyphs_are_announced() {
    const page = boot({ draw: false });
    answerDraw(page, { refuse: "g" });
    assert.equal(page.status(),
                 "Drew 9 glyphs in 0.50 s; 1 could not be drawn at these settings (listed below).");
    assert.equal(page.els.problems.hidden, false);
    assert.match(page.els.problems.textContent, /“g” cannot be drawn/);
    // a surprise whose settings the engine partly refuses says so when drawn
    page.els.surprise.click();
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
