// The playground's worker (site/worker.js) under Node, timed as a visitor
// meets it: boot, then for each style what the page sends on selecting it --
// a describe, then a draw of the specimen field's text at the style's own
// settings with its own renderer -- each awaited to its answer.
//
//   node worker_load.mjs <site dir> <node_modules dir> [style ...]
//
// <site dir> is what tools/build_site.py assembles (worker.js, engine.json,
// the wheel, py/); <node_modules dir> holds pyodide and canvaskit-wasm at the
// versions worker.js pins, with the package wheels beside Pyodide
// (tools/fetch_site_engine.py).  With no style named, every style the worker
// offers is read, in the order it gives them.
//
// The worker's own source runs, with three strings changed: the two CDN
// bases and the import of Pyodide point at the local copies.  Each is
// asserted to occur exactly once and the local copy's version to be the one
// pinned, so a worker that loads something else fails here instead of
// timing another engine.
//
// Prints one JSON object: {boot, styles: [{style, renderer, describe, draw,
// glyphs, errors}]}, times in seconds.

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const [siteDir, modulesDir, ...wanted] = process.argv.slice(2).map((a, i) =>
  i < 2 ? path.resolve(a) : a);
if (!siteDir || !modulesDir) {
  console.error("usage: node worker_load.mjs <site dir> <node_modules dir> [style ...]");
  process.exit(2);
}

const workerPath = path.join(siteDir, "worker.js");
let source = fs.readFileSync(workerPath, "utf8");

function version(name) {
  return JSON.parse(fs.readFileSync(path.join(modulesDir, name, "package.json"), "utf8")).version;
}

function swap(pattern, replacement, what) {
  const found = source.match(new RegExp(pattern, "g")) || [];
  if (found.length !== 1) throw new Error(`worker.js: expected one ${what}, found ${found.length}`);
  source = source.replace(new RegExp(pattern), replacement);
}

const pyodideDir = path.join(modulesDir, "pyodide") + path.sep;
const canvaskitDir = path.join(modulesDir, "canvaskit-wasm", "bin") + path.sep;
const pinnedPyodide = source.match(/\/pyodide\/v([^/"]+)\/full\/pyodide\.mjs"/)?.[1];
const pinnedCanvaskit = source.match(/canvaskit-wasm@([^/"]+)\/bin\//)?.[1];
if (pinnedPyodide !== version("pyodide")) {
  throw new Error(`worker.js pins Pyodide ${pinnedPyodide}; ${modulesDir} has ${version("pyodide")}`);
}
if (pinnedCanvaskit !== version("canvaskit-wasm")) {
  throw new Error(`worker.js pins CanvasKit ${pinnedCanvaskit}; ${modulesDir} has ${version("canvaskit-wasm")}`);
}
swap('from "https://[^"]*/pyodide\\.mjs"',
     `from ${JSON.stringify(pathToFileURL(pyodideDir + "pyodide.mjs").href)}`, "Pyodide import");
swap('const PYODIDE_BASE = "[^"]*"', `const PYODIDE_BASE = ${JSON.stringify(pyodideDir)}`,
     "PYODIDE_BASE");
swap('const CANVASKIT_BASE = "[^"]*"', `const CANVASKIT_BASE = ${JSON.stringify(canvaskitDir)}`,
     "CANVASKIT_BASE");

// What a module worker has and Node does not: self, its location, postMessage,
// and a fetch that reads the local files.  CanvasKit's Node branch reads its
// wasm with require("fs") from the path locateFile gives, and the worker
// gives it a blob URL of the bytes it checked, which fs cannot read: here a
// blob URL is a file holding the blob's bytes, so CanvasKit runs exactly the
// checked bytes as it does in a browser.
globalThis.self = globalThis;
globalThis.location = { href: pathToFileURL(workerPath).href };
globalThis.require = createRequire(import.meta.url);
globalThis.__dirname = canvaskitDir;
const blobParts = new WeakMap();
globalThis.Blob = class extends Blob {
  constructor(parts = [], options) {
    super(parts, options);
    blobParts.set(this, parts);
  }
};
const blobDir = fs.mkdtempSync(path.join(os.tmpdir(), "worker-load-"));
process.on("exit", () => fs.rmSync(blobDir, { recursive: true, force: true }));
let blobCount = 0;
URL.createObjectURL = (blob) => {
  const file = path.join(blobDir, `blob-${++blobCount}`);
  fs.writeFileSync(file, Buffer.concat(blobParts.get(blob).map((part) => Buffer.from(part))));
  return pathToFileURL(file).href;
};
URL.revokeObjectURL = () => {};
const realFetch = globalThis.fetch;
globalThis.fetch = async (url) => {
  const href = String(url);
  if (/^https?:/.test(href)) return realFetch(url);
  const file = href.startsWith("file:") ? new URL(href) : href;
  try {
    return new Response(fs.readFileSync(file), { status: 200 });
  } catch {
    return new Response("", { status: 404 });
  }
};

const waiting = new Map();          // type -> resolve
const errors = [];
let fatal = null;
let glyphs = [];
globalThis.postMessage = (msg) => {
  if (msg.type === "fatal") fatal = msg.message;
  if (msg.type === "error") errors.push(`${msg.request}: ${msg.message}`);
  if (msg.type === "glyph") glyphs.push(msg.glyph);
  const resolve = waiting.get(msg.type) || ((msg.type === "error" || msg.type === "fatal")
    && [...waiting.values()][0]);
  if (resolve) resolve(msg);
};
const answer = (...types) => new Promise((resolve) => {
  for (const type of types) waiting.set(type, (msg) => { waiting.clear(); resolve(msg); });
});
const send = (msg) => self.onmessage({ data: msg });

const specimen = fs.readFileSync(path.join(siteDir, "index.html"), "utf8")
  .match(/id="specimen"[^>]*value="([^"]*)"/)?.[1];
if (!specimen) throw new Error("index.html: no specimen field value");
const chars = [...new Set(Array.from(specimen))];

const moduleFile = path.join(path.dirname(workerPath), ".worker-load.mjs");
fs.writeFileSync(moduleFile, source);
const t0 = performance.now();
const ready = answer("ready", "fatal");
try {
  await import(pathToFileURL(moduleFile).href);
} finally {
  fs.rmSync(moduleFile);
}
const booted = await ready;
if (booted.type !== "ready") {
  console.error(`the worker did not start: ${fatal}`);
  process.exit(1);
}
const out = { boot: (performance.now() - t0) / 1000, specimen, styles: [] };

let id = 0;
for (const style of wanted.length ? wanted : booted.styles) {
  const row = { style, errors: [] };
  errors.length = 0;
  glyphs = [];
  let t = performance.now();
  const described = answer("described", "error");
  send({ type: "describe", id: ++id, style });
  const info = await described;
  row.describe = (performance.now() - t) / 1000;
  if (info.type === "described") {
    row.renderer = info.data.renderer;
    t = performance.now();
    const drawn = answer("drawn", "error");
    send({ type: "draw", id: ++id, style, params: {}, renderer: info.data.renderer,
           options: {}, chars });
    const done = await drawn;
    row.draw = (performance.now() - t) / 1000;
    row.glyphs = glyphs.filter((g) => !g.error).length;
    row.refused = glyphs.filter((g) => g.error).map((g) => `${g.char}: ${g.error}`);
    if (done.type === "drawn") row.missing = done.missing;
  }
  row.errors = [...errors];
  out.styles.push(row);
}
console.log(JSON.stringify(out));
process.exit(0);
