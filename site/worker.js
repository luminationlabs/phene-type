// The engine, in a Web Worker: Pyodide runs the unmodified phene-type wheel,
// and CanvasKit (Skia compiled to WebAssembly) does the path boolean operations
// that the native build gets from skia-pathops, through the pure-Python
// `pathops` in ./py/pathops/.
//
// Messages in (from app.js):
//   {type: "describe", id, style}
//   {type: "draw", id, style, params, renderer, options, chars}
//                                               one build per character; a newer
//                                               draw abandons an older one
//   {type: "font", id, style, params, renderer, options}
//   {type: "randomize", id, style, params, how, seed, strength}
//                                               abandons a running draw
// Messages out:
//   {type: "status", text}                      loading progress
//   {type: "ready", styles, renderers, version}
//   {type: "described", id, data}
//   {type: "glyph", id, metrics, glyph}         one per character, as it finishes
//   {type: "drawn", id, count, seconds, missing}
//   {type: "font", id, bytes, omitted, file, seconds}
//                                               bytes is a transferred ArrayBuffer;
//                                               omitted lists characters left out;
//                                               file is the name to save it as
//   {type: "randomized", id, style, params}     the new settings, all of them
//   {type: "error", id, message}
//   {type: "fatal", message}                    the engine could not start
//
// A module worker (app.js starts it with {type: "module"}): Pyodide no longer
// runs in a classic worker.

import { loadPyodide } from "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs";

const PYODIDE_BASE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const CANVASKIT_BASE = "https://cdn.jsdelivr.net/npm/canvaskit-wasm@0.42.0/bin/";
const PACKAGES = ["numpy", "fonttools", "pyyaml", "micropip"];
const PY_FILES = ["pathops/__init__.py", "playground.py"];
const PY_ROOT = "/playground";

let py = null;
let latestDraw = -1;
const queue = [];
let working = false;

const status = (text) => postMessage({ type: "status", text });
const here = (path) => new URL(path, self.location.href).href;
const yieldToMessages = () => new Promise((resolve) => setTimeout(resolve, 0));

async function fetchOk(url, as) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
  return as === "text" ? response.text() : new Uint8Array(await response.arrayBuffer());
}

// A file's bytes, once their SHA-384 is the digest pinned for it (in the
// Subresource Integrity form "sha384-<base64>"); anything else is refused.
async function fetchPinned(url, pin) {
  const bytes = await fetchOk(url);
  if (typeof pin !== "string" || !pin.startsWith("sha384-")) {
    throw new Error(`${url}: no SHA-384 is pinned for it; refusing to run it`);
  }
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-384", bytes));
  if (btoa(String.fromCharCode(...digest)) !== pin.slice("sha384-".length)) {
    throw new Error(`${url}: its SHA-384 is not the pinned one; refusing to run it`);
  }
  return bytes;
}

// The five raw Skia calls the pathops port needs, over CanvasKit's flat
// command arrays ([verb, x, y, ...]).  Fill type 0 is winding, 1 even-odd.
async function installSkop() {
  // CanvasKit's script and its WebAssembly come from the CDN and run only if
  // their digests are those engine-digests.json records, which
  // tools/fetch_site_engine.py --pin writes from the npm package.
  const pins = JSON.parse(await fetchOk(here("engine-digests.json"), "text"))["canvaskit-wasm"] ?? {};
  const [script, wasm] = await Promise.all(["canvaskit.js", "canvaskit.wasm"].map(
    (file) => fetchPinned(CANVASKIT_BASE + file, pins[file])));
  // canvaskit.js is a classic script with no module export, and a module
  // worker has no importScripts: evaluate the checked bytes and keep the one
  // name they define.  The checked WebAssembly is handed over as a blob URL,
  // so CanvasKit does not fetch its own unchecked copy.
  const source = new TextDecoder().decode(script);
  const CanvasKitInit = new Function(source + "\nreturn CanvasKitInit;")();
  const wasmURL = URL.createObjectURL(new Blob([wasm], { type: "application/wasm" }));
  let CK;
  try {
    CK = await CanvasKitInit({ locateFile: () => wasmURL });
  } finally {
    URL.revokeObjectURL(wasmURL);
  }
  const fillType = (f) => (f & 1 ? CK.FillType.EvenOdd : CK.FillType.Winding);
  const make = (cmds, fill) => {
    const path = CK.Path.MakeFromCmds(cmds);
    path.setFillType(fillType(fill));
    return path;
  };
  const result = (path) => {
    if (!path) return null;
    const out = [path.toCmds(), path.getFillType().value];
    path.delete();
    return out;
  };
  self.skop = {
    simplify(cmds, fill) {
      const a = make(cmds, fill);
      const r = a._makeSimplified();
      a.delete();
      return result(r);
    },
    op(c1, f1, c2, f2, op) {
      const a = make(c1, f1), b = make(c2, f2);
      const r = CK.Path.MakeFromOp(a, b, CK.PathOp.values[op]);
      a.delete();
      b.delete();
      return result(r);
    },
    bounds(cmds) {
      const a = make(cmds, 0);
      const r = a.isEmpty() ? null : Float32Array.from(a.computeTightBounds());
      a.delete();
      return r;
    },
    containsAll(cmds, fill, pts) {
      const a = make(cmds, fill);
      let ok = true;
      for (let i = 0; i < pts.length; i += 2) {
        if (!a.contains(pts[i], pts[i + 1])) { ok = false; break; }
      }
      a.delete();
      return ok;
    },
    containsEach(cmds, fill, pts) {
      const a = make(cmds, fill);
      const out = new Uint8Array(pts.length / 2);
      for (let i = 0; i < pts.length; i += 2) {
        out[i / 2] = a.contains(pts[i], pts[i + 1]) ? 1 : 0;
      }
      a.delete();
      return out;
    },
  };
}

async function boot() {
  const t0 = performance.now();
  status("Loading Python (Pyodide) and the path engine (CanvasKit)…");
  // Side by side; a refused CanvasKit stops the boot at once.
  [py] = await Promise.all([loadPyodide({ indexURL: PYODIDE_BASE }), installSkop()]);
  status("Loading numpy, fontTools and PyYAML…");
  await py.loadPackage(PACKAGES);
  status("Installing the engine…");
  const engine = JSON.parse(await fetchOk(here("engine.json"), "text"));
  const wheelPath = "/tmp/" + engine.wheel;
  py.FS.writeFile(wheelPath, await fetchOk(here(engine.wheel)));
  await py.pyimport("micropip").install.callKwargs("emfs:" + wheelPath, { deps: false });
  for (const file of PY_FILES) {
    const target = `${PY_ROOT}/${file}`;
    py.FS.mkdirTree(target.slice(0, target.lastIndexOf("/")));
    py.FS.writeFile(target, await fetchOk(here("py/" + file), "text"));
  }
  status("Reading the corpus and the ledger…");
  py.runPython(`
import sys, json
sys.path.insert(0, ${JSON.stringify(PY_ROOT)})
import playground
def _call(name, args):
    return json.dumps(getattr(playground, name)(*json.loads(args)))
def _font(style, params, renderer, options):
    report = playground.font_report(style, json.loads(params), renderer,
                                    json.loads(options))
    return report["bytes"], json.dumps(report["omitted"]), report["file"]
playground._corpus()
`);
  const call = py.globals.get("_call");
  const styles = JSON.parse(call("styles", "[]"));
  const renderers = JSON.parse(call("renderers", "[]"));
  call.destroy();
  postMessage({ type: "ready", styles, renderers, version: engine.version,
                seconds: (performance.now() - t0) / 1000 });
}

function call(name, ...args) {
  const fn = py.globals.get("_call");
  try {
    return JSON.parse(fn(name, JSON.stringify(args)));
  } finally {
    fn.destroy();
  }
}

async function runDraw(msg) {
  const t0 = performance.now();
  let count = 0;
  const missing = [];
  for (const ch of msg.chars) {
    await yieldToMessages();               // let a newer draw arrive
    if (msg.id !== latestDraw) return;     // and give way to it
    const out = call("draw", msg.style, msg.params, ch, msg.renderer, msg.options);
    missing.push(...out.missing);
    for (const glyph of out.glyphs) {
      postMessage({ type: "glyph", id: msg.id, metrics: out.metrics, glyph });
      if (!glyph.error) count += 1;
    }
  }
  postMessage({ type: "drawn", id: msg.id, count, missing,
                seconds: (performance.now() - t0) / 1000 });
}

function runFont(msg) {
  const t0 = performance.now();
  const fn = py.globals.get("_font");
  let proxy;
  try {
    proxy = fn(msg.style, JSON.stringify(msg.params), msg.renderer,
               JSON.stringify(msg.options));
    const [bytes, omitted, file] = proxy.toJs();
    postMessage({ type: "font", id: msg.id, bytes: bytes.buffer,
                  omitted: JSON.parse(omitted), file,
                  seconds: (performance.now() - t0) / 1000 }, [bytes.buffer]);
  } finally {
    if (proxy) proxy.destroy();
    fn.destroy();
  }
}

async function handle(msg) {
  try {
    if (msg.type === "describe") {
      postMessage({ type: "described", id: msg.id, data: call("describe", msg.style) });
    } else if (msg.type === "draw") {
      if (msg.id === latestDraw) await runDraw(msg);
    } else if (msg.type === "font") {
      runFont(msg);
    } else if (msg.type === "randomize") {
      postMessage({ type: "randomized", id: msg.id, style: msg.style,
                    params: call("randomize", msg.style, msg.params, msg.how, msg.seed,
                                 msg.strength ?? 1) });
    }
  } catch (err) {
    postMessage({ type: "error", id: msg.id, request: msg.type, message: pyMessage(err) });
  }
}

function pyMessage(err) {
  const text = String((err && err.message) || err);
  const lines = text.trim().split("\n").filter(Boolean);
  return lines[lines.length - 1] || text;   // a Python traceback ends with the error
}

async function pump() {
  if (working || !py) return;
  working = true;
  while (queue.length) await handle(queue.shift());
  working = false;
}

self.onmessage = (event) => {
  const msg = event.data;
  // A randomize is followed by a draw of its own settings: the one running
  // now is already stale.
  if (msg.type === "draw" || msg.type === "randomize") latestDraw = msg.id;
  queue.push(msg);
  pump();
};

boot().then(pump, (err) => postMessage({ type: "fatal", message: pyMessage(err) }));
