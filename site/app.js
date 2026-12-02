// The page: controls, the live preview and the download.  All engine work is
// in worker.js; this file only sends requests and draws what comes back.
"use strict";

const DEFAULT_STYLE = "neutral-grotesque";
const SVG_NS = "http://www.w3.org/2000/svg";

const $ = (id) => document.getElementById(id);
const els = {
  style: $("style"), styleHint: $("style-hint"), knobs: $("knobs"),
  groups: $("groups"), reset: $("reset"), specimen: $("specimen"),
  canvas: $("canvas"), status: $("status"), problems: $("problems"),
  build: $("build"), buildNote: $("build-note"), viewer: $("viewer"),
  nudge: $("nudge"), surprise: $("surprise"),
  stage: $("stage"), specimenField: $("specimen-field"), stageFoot: $("stage-foot"),
};

const state = {
  ready: false,
  style: null,
  info: null,          // describe() for the current style
  dials: new Map(),    // path -> dial
  params: {},          // path -> value, only the dials moved from the style's own
  cache: new Map(),    // settings key -> Map(char -> glyph)
  shown: new Map(),    // char -> last glyph drawn without error, any settings
  metrics: null,
  missing: new Set(),
  nextId: 1,
  drawId: 0,
  drawKeys: new Map(), // draw request id -> settings key it was drawn for
  fontId: 0,
  randomizeId: 0,      // the randomize request still awaited, else 0
  inputs: new Map(),   // path -> {range, number, row, dial}, current style only
  dead: false,         // the worker has stopped; nothing more will come back
};

const worker = new Worker("worker.js", { type: "module" });

function send(msg) {
  msg.id = state.nextId++;
  worker.postMessage(msg);
  return msg.id;
}

function setStatus(text) { els.status.textContent = text; }

function sentence(text) { return /[.!?…]$/.test(text) ? text : text + "."; }

// --- settings ---------------------------------------------------------------

function settingsKey(style = state.style, params = state.params) {
  const sorted = Object.keys(params).sort().map((k) => [k, params[k]]);
  return style + "|" + JSON.stringify(sorted);
}

function glyphsFor(key) {
  if (!state.cache.has(key)) {
    state.cache.set(key, new Map());
    // keep the most recent settings only; a drag visits hundreds
    while (state.cache.size > 24) state.cache.delete(state.cache.keys().next().value);
  }
  return state.cache.get(key);
}

function distinct(text) { return [...new Set(Array.from(text))]; }

// --- requests ---------------------------------------------------------------

function requestDraw() {
  if (!state.ready || !state.info) return;
  const have = glyphsFor(settingsKey());
  const chars = distinct(els.specimen.value)
    .filter((ch) => !have.has(ch) && !state.missing.has(ch));
  render();
  // While new settings are awaited the status line keeps saying so.
  if (!chars.length) {
    if (!state.randomizeId) setStatus(shownStatus());
    return;
  }
  state.drawId = send({ type: "draw", style: state.style,
                        params: { ...state.params }, chars });
  state.drawKeys.set(state.drawId, settingsKey());
  if (!state.randomizeId) setStatus("Drawing…");
}

// The characters of the specimen the engine refused at a settings key.
function refused(key = settingsKey()) {
  const glyphs = glyphsFor(key);
  return distinct(els.specimen.value).filter((ch) => glyphs.get(ch)?.error);
}

// A refusal is said in the status line, which is a live region, as a count
// at the end of a draw; the list under the preview says which glyphs and why
// and is not itself live, so a redraw does not read every message out again.
function refusedNote(key) {
  const n = refused(key).length;
  return n ? `; ${n} could not be drawn at these settings (listed below)` : "";
}

// The status once everything the specimen needs is drawn or known missing.
function shownStatus() {
  const chars = distinct(els.specimen.value).filter((ch) => !state.missing.has(ch));
  if (!els.specimen.value) return "Type some text to see it drawn.";
  if (!chars.length) return "None of these characters is in the character set.";
  const n = chars.length - refused().length;
  return `${n} glyph${n === 1 ? "" : "s"} drawn${refusedNote()}.`;
}

let drawQueued = false;
function scheduleDraw() {            // at most one request per animation frame
  if (drawQueued) return;
  drawQueued = true;
  requestAnimationFrame(() => { drawQueued = false; requestDraw(); });
}

function selectStyle(style) {
  // The old style's controls stay on the page until the new ones are read;
  // they must not write a dial the new style may not have.
  for (const { range, number } of state.inputs.values()) {
    range.disabled = number.disabled = true;
  }
  state.inputs.clear();
  state.randomizeId = 0;
  state.style = style;
  state.params = {};
  state.info = null;
  els.style.value = style;
  els.reset.disabled = true;
  shuffleBusy(true);
  send({ type: "describe", style });
  setStatus(`Reading the dials of ${style}…`);
}

// --- worker messages --------------------------------------------------------

worker.onmessage = (event) => {
  const msg = event.data;
  switch (msg.type) {
    case "status":
      setStatus(msg.text);
      break;
    case "ready":
      state.ready = true;
      fillStyles(msg.styles);
      setStatus(`Engine ${msg.version} ready in ${msg.seconds.toFixed(1)} s.`);
      selectStyle(msg.styles.includes(DEFAULT_STYLE) ? DEFAULT_STYLE : msg.styles[0]);
      break;
    case "described":
      if (msg.data.style !== state.style) break;
      state.info = msg.data;
      buildControls(msg.data);
      els.style.disabled = false;
      els.build.disabled = false;
      shuffleBusy(false);
      requestDraw();
      break;
    case "randomized":
      // A change made since the click has already set randomizeId to 0.
      if (msg.id !== state.randomizeId) break;
      state.randomizeId = 0;
      shuffleBusy(false);
      if (msg.style === state.style && state.info) applyParams(msg.params);
      break;
    case "glyph": {
      // A glyph from an older request is still right for its own settings.
      const key = state.drawKeys.get(msg.id);
      if (!key) break;
      const glyph = msg.glyph;
      glyphsFor(key).set(glyph.char, glyph);
      if (!glyph.error) state.shown.set(glyph.char, glyph);
      if (msg.metrics) state.metrics = msg.metrics;
      render();
      break;
    }
    case "drawn": {
      const key = state.drawKeys.get(msg.id);
      state.drawKeys.delete(msg.id);
      msg.missing.forEach((ch) => state.missing.add(ch));
      if (msg.id !== state.drawId) break;
      render();
      // A draw for settings since left (a Reset to settings already drawn
      // sends none) says nothing about what is shown.
      if (state.randomizeId || key !== settingsKey()) break;
      setStatus(`Drew ${msg.count} glyph${msg.count === 1 ? "" : "s"} in ` +
                `${msg.seconds.toFixed(2)} s${refusedNote(key)}.`);
      break;
    }
    case "font":
      if (msg.id !== state.fontId) break;
      download(msg.bytes);
      fontBusy(false, `Built in ${msg.seconds.toFixed(1)} s.` +
        (msg.omitted.length
          ? ` Left out, because the engine cannot draw ${msg.omitted.length === 1 ? "it" : "them"} at these settings: ` +
            msg.omitted.map((ch) => `“${ch}”`).join(" ") + "."
          : ""));
      break;
    case "error":
      if (msg.request === "font" && msg.id === state.fontId) {
        fontBusy(false, "The font could not be built: " + msg.message);
      } else if (msg.request === "randomize" && msg.id === state.randomizeId) {
        state.randomizeId = 0;
        shuffleBusy(false);
        // The request stopped whatever draw was running; draw what is left.
        requestDraw();
        setStatus(sentence("New settings could not be picked: " + msg.message));
      } else if (msg.request === "randomize") {
        requestDraw();                 // abandoned, but it still stopped a draw
      } else {
        setStatus("Error: " + msg.message);
      }
      break;
    case "fatal":
      stop("The engine could not start: " + msg.message);
      break;
  }
};

worker.onerror = (event) => {
  stop((state.ready ? "The engine stopped: " : "The engine could not start: ") +
       (event.message || "worker error"));
};

// The worker is gone: say so once, and leave nothing that looks as if it
// could still answer.  Every control that would send it a request is
// disabled, a build in progress is reported as failed, and nothing is busy.
function stop(text) {
  if (state.dead) return;
  state.dead = true;
  state.ready = false;
  worker.terminate();
  const building = els.build.classList.contains("busy");
  state.randomizeId = state.fontId = 0;
  fontBusy(false, building ? "The font could not be built: the engine stopped." : "");
  shuffleBusy(false);
  els.style.disabled = els.reset.disabled = true;
  for (const { range, number } of state.inputs.values()) {
    range.disabled = number.disabled = true;
  }
  setStatus(sentence(text) + " Reload the page to start it again.");
}

// --- the preview ------------------------------------------------------------

function render() {
  const m = state.metrics;
  const svg = els.canvas;
  if (!m) return;
  const current = glyphsFor(settingsKey());
  const text = Array.from(els.specimen.value);
  const problems = new Map();
  const pad = m.upm * 0.06;
  const top = Math.max(m.ascender, m.cap_height) + pad;
  const bottom = m.descender - pad;
  const missingWidth = m.upm * 0.5;
  const parts = [];
  let x = 0;
  for (const ch of text) {
    const now = current.get(ch);
    if (now && now.error) problems.set(ch, now.error);
    const glyph = now && !now.error ? now : state.shown.get(ch);
    if (glyph) {
      if (glyph.d) {
        const cls = now && !now.error ? "glyph" : now ? "glyph failed" : "glyph";
        parts.push(`<path class="${cls}" transform="translate(${x} 0)" d="${glyph.d}"/>`);
      }
      x += glyph.advance;
    } else if (state.missing.has(ch)) {
      parts.push(`<rect class="absent" x="${x + missingWidth * 0.15}" y="0" ` +
                 `width="${missingWidth * 0.7}" height="${m.cap_height}"/>`);
      x += missingWidth;
    } else {
      x += missingWidth * 0.6;                       // not drawn yet
    }
  }
  const width = Math.max(x, m.upm);
  const guide = (y, cls) =>
    `<line class="${cls}" x1="0" x2="${width}" y1="${y}" y2="${y}"/>`;
  svg.setAttribute("viewBox", `0 ${-top} ${width} ${top - bottom}`);
  svg.innerHTML =
    `<g class="guides">${guide(0, "baseline")}${guide(-m.x_height, "xheight")}</g>` +
    `<g transform="scale(1 -1)">${parts.join("")}</g>`;
  showProblems(problems);
}

function showProblems(problems) {
  const missing = distinct(els.specimen.value).filter((ch) => state.missing.has(ch));
  const items = [];
  if (missing.length) {
    items.push(`Not in the character set, shown as a box: ${missing.map(quote).join(" ")}`);
  }
  for (const [ch, message] of problems) {
    items.push(`${quote(ch)} cannot be drawn with these settings: ${message}`);
  }
  els.problems.hidden = !items.length;
  els.problems.replaceChildren(...items.map((text) => {
    const li = document.createElement("li");
    li.textContent = text;
    return li;
  }));
}

function quote(ch) { return ch === " " ? "space" : `“${ch}”`; }

// --- controls ---------------------------------------------------------------

function fillStyles(styles) {
  const shipped = styles.filter((s) => !s.startsWith("test-"));
  const tests = styles.filter((s) => s.startsWith("test-"));
  els.style.replaceChildren(...shipped.map(option));
  if (tests.length) {
    const group = document.createElement("optgroup");
    group.label = "Test styles (they exercise alternate letterforms)";
    group.append(...tests.map(option));
    els.style.append(group);
  }
}

function option(name) {
  const o = document.createElement("option");
  o.value = name;
  o.textContent = name;
  return o;
}

function label(path) {
  if (path === "playground.weight") return "Weight (all glyphs)";
  if (path === "widths.scale") return "Width (all glyphs)";
  if (path === "weights.stem") return "Stem weight, x-height glyphs";
  if (path === "weights.cap_stem") return "Stem weight, capitals and figures";
  if (path === "metrics.x_height") return "x-height";
  if (path.startsWith("axes.")) {
    const name = path.slice(5).replace(/-/g, " ");
    return name[0].toUpperCase() + name.slice(1);
  }
  const [block, ...rest] = path.split(".");
  let text = rest.join(" ");
  if (block === "widths") text = text.replace(/@width$/, "");
  text = text.replace("@", " · ").replace(/_/g, " ");
  return block === "counters" ? `counter ${text}` : text;
}

function decimals(step) { return Math.max(0, -Math.floor(Math.log10(step) + 1e-9)); }

function format(dial, value) { return Number(value).toFixed(decimals(dial.step)); }

function dialRow(dial) {
  const row = document.createElement("div");
  row.className = "dial";
  row.title = dial.path;
  const id = "d-" + dial.path.replace(/[^a-zA-Z0-9_-]/g, "_");
  const head = document.createElement("div");
  head.className = "dial-label";
  const name = document.createElement("label");
  name.htmlFor = id;
  name.textContent = label(dial.path);
  const number = document.createElement("input");
  number.type = "number";
  number.className = "dial-value";
  number.step = dial.step;
  number.setAttribute("aria-label", label(dial.path) + " value");
  head.append(name, number);

  const range = document.createElement("input");
  range.type = "range";
  range.id = id;
  range.min = dial.min;
  range.max = dial.max;
  range.step = dial.step;

  const band = document.createElement("div");
  band.className = "band";
  const span = dial.max - dial.min || 1;
  const pct = (v) => `${(100 * (v - dial.min)) / span}%`;
  if (dial.band) {
    const lo = dial.neutral !== null && dial.path.startsWith("tunables.")
      ? dial.band[0] - dial.neutral : dial.band[0];
    const hi = dial.neutral !== null && dial.path.startsWith("tunables.")
      ? dial.band[1] - dial.neutral : dial.band[1];
    const shade = document.createElement("span");
    shade.className = "band-range";
    shade.style.left = pct(Math.max(lo, dial.min));
    shade.style.width = `calc(${pct(Math.min(hi, dial.max))} - ${pct(Math.max(lo, dial.min))})`;
    band.append(shade);
  }
  const tick = document.createElement("span");
  tick.className = "band-tick";
  tick.style.left = pct(dial.value);
  band.append(tick);

  row.append(head, range, band);
  if (dial.geared) {
    const note = document.createElement("p");
    note.className = "hint";
    note.textContent = `Geared by ${dial.geared}; moving it here unhooks it.`;
    row.append(note);
  }
  if (dial.doc) {
    const note = document.createElement("p");
    note.className = "hint";
    note.textContent = dial.doc + (dial.drives && dial.drives.length
      ? ` Moves: ${dial.drives.join(", ")}.` : "");
    row.append(note);
  }

  const set = (value, from) => {
    if (state.inputs.get(dial.path)?.range !== range) return;   // a stale row
    const v = Number(value);
    if (!Number.isFinite(v)) return;
    cancelRandomize();
    if (from !== range) range.value = v;
    if (from !== number) number.value = format(dial, v);
    if (Math.abs(v - dial.value) < dial.step / 2) delete state.params[dial.path];
    else state.params[dial.path] = v;
    row.classList.toggle("moved", dial.path in state.params);
    markGroups();
    els.reset.disabled = !Object.keys(state.params).length;
    scheduleDraw();
  };
  range.addEventListener("input", () => set(range.value, range));
  number.addEventListener("change", () => set(number.value, number));
  range.value = dial.value;
  number.value = format(dial, dial.value);
  state.inputs.set(dial.path, { range, number, row, dial });
  return row;
}

function buildControls(info) {
  state.inputs.clear();
  state.dials.clear();
  els.styleHint.textContent = `Drawn by the ${info.renderer} renderer, seed ${info.seed}.`;
  els.knobs.replaceChildren(...info.knobs.map(dialRow));
  els.groups.replaceChildren(...info.groups.map((group) => {
    const details = document.createElement("details");
    details.className = "group";
    details.dataset.kind = group.kind;
    const summary = document.createElement("summary");
    summary.innerHTML = `<span></span><span class="count"></span>`;
    summary.firstChild.textContent = group.label;
    details.append(summary);
    if (group.kind === "kerning") {
      const p = document.createElement("p");
      p.className = "hint";
      p.textContent = "Kerning changes the downloaded font only; the preview is unkerned.";
      details.append(p);
    }
    details.append(...group.dials.map(dialRow));
    return details;
  }));
  markGroups();
}

function markGroups() {
  for (const details of els.groups.querySelectorAll("details")) {
    const moved = details.querySelectorAll(".dial.moved").length;
    const total = details.querySelectorAll(".dial").length;
    details.querySelector(".count").textContent = moved ? `${moved} moved · ${total}` : `${total}`;
  }
}

// Set every slider at once from a full set of settings (a dial not named is
// at the style's own value) and draw once.
function applyParams(params) {
  state.params = {};
  for (const { range, number, row, dial } of state.inputs.values()) {
    const v = dial.path in params ? Number(params[dial.path]) : dial.value;
    range.value = v;
    number.value = format(dial, v);
    if (Math.abs(v - dial.value) >= dial.step / 2) state.params[dial.path] = v;
    row.classList.toggle("moved", dial.path in state.params);
  }
  markGroups();
  els.reset.disabled = !Object.keys(state.params).length;
  requestDraw();
}

function reset() {
  cancelRandomize();
  applyParams({});
}

// --- randomize --------------------------------------------------------------

// While new settings are on their way the buttons say so (aria-disabled)
// rather than being disabled: a disabled button drops the keyboard focus.
// Before a style's dials are read they are disabled outright.
function shuffleBusy(busy) {
  state.shuffling = busy;
  for (const button of [els.nudge, els.surprise]) {
    button.disabled = !state.info || state.dead;
    button.setAttribute("aria-disabled", busy && !button.disabled ? "true" : "false");
  }
}

// Any change the visitor makes to the settings after asking for new ones --
// Reset, a slider, a number, a knob -- wins: the new settings, built from the
// old ones, are dropped when they come.  The status line is set again by the
// draw the change asks for.
function cancelRandomize() {
  if (!state.randomizeId) return;
  state.randomizeId = 0;
  shuffleBusy(false);
}

// The worker picks the settings (playground.randomize, which knows which
// dials an axis or the weight knob drives); the page only supplies the seed.
function randomize(how) {
  if (!state.ready || !state.info || state.shuffling || state.dead) return;
  shuffleBusy(true);
  state.randomizeId = send({
    type: "randomize", style: state.style, params: { ...state.params }, how,
    seed: Math.floor(Math.random() * 2 ** 32),
  });
  setStatus(how === "nudge" ? "Nudging the dials…" : "Picking new settings…");
}

// --- download ---------------------------------------------------------------

function fontBusy(busy, note) {
  els.build.disabled = busy || state.dead;
  els.build.classList.toggle("busy", busy);
  els.build.textContent = busy ? "Building the font…" : "Build font and download (.otf)";
  els.build.setAttribute("aria-busy", busy ? "true" : "false");
  if (note) els.buildNote.textContent = note;
}

function download(buffer) {
  const blob = new Blob([buffer], { type: "font/otf" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `PheneType-${state.style}-custom.otf`;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

els.build.addEventListener("click", () => {
  fontBusy(true, "Computing all 101 characters, spacing and kerning…");
  state.fontId = send({ type: "font", style: state.style, params: { ...state.params } });
});

els.style.addEventListener("change", () => selectStyle(els.style.value));
els.reset.addEventListener("click", reset);
els.nudge.addEventListener("click", () => randomize("nudge"));
els.surprise.addEventListener("click", () => randomize("surprise"));
els.specimen.addEventListener("input", scheduleDraw);

// On a wide screen the whole stage column sticks to the top of the window
// only while it fits there (style.css, .stage-fits); otherwise the preview
// alone sticks, so the column never needs a scroll of its own.  Its height is
// read from where its first and last parts lie in the flow, which neither
// way of sticking moves.
function fitStage() {
  const top = els.specimenField.getBoundingClientRect().top;
  const bottom = els.stageFoot.getBoundingClientRect().bottom;
  const pad = getComputedStyle(els.stage);
  const height = bottom - top + parseFloat(pad.paddingTop) + parseFloat(pad.paddingBottom);
  const root = document.documentElement;
  root.classList.toggle("stage-fits", height <= root.clientHeight);
}

// On a narrow screen the preview is a bar stuck to the top of the window; the
// page keeps its height in --viewer-height so that a control reached by
// keyboard scrolls into view below the bar (style.css, scroll-padding-top).
if ("ResizeObserver" in window) {
  new ResizeObserver(([entry]) => {
    document.documentElement.style.setProperty(
      "--viewer-height", `${Math.ceil(entry.borderBoxSize?.[0]?.blockSize ?? entry.target.offsetHeight)}px`);
  }).observe(els.viewer);
  const stageParts = new ResizeObserver(fitStage);
  for (const part of [els.specimenField, els.viewer, els.stageFoot]) stageParts.observe(part);
}
window.addEventListener("resize", fitStage);
fitStage();
