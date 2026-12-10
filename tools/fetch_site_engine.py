#!/usr/bin/env python3
"""Fetch the browser engine the playground runs on, for running it under Node.

    python tools/fetch_site_engine.py            # into build/site-engine/
    python tools/fetch_site_engine.py --check    # say what is there; fetch nothing
    python tools/fetch_site_engine.py --pin      # and write site/engine-digests.json

The page (``site/worker.js``) loads Pyodide, four of its packages and
CanvasKit from the jsDelivr CDN at the versions it pins.
``tests/test_site_load.py`` runs that worker under Node, so it needs the same
engine on disk.  This tool reads the pins from ``site/worker.js`` and writes

``build/site-engine/node_modules/``
    ``pyodide`` and ``canvaskit-wasm`` at the pinned versions, installed with
    ``npm``, and in ``pyodide/`` the wheels of the packages the worker loads
    (and what they depend on), downloaded from the pinned Pyodide release and
    checked against the sha256 its ``pyodide-lock.json`` gives.

It needs ``npm`` and a network.  It is idempotent: what is already in place at
the pinned version is kept, so a cached directory costs nothing.  ``build/``
is gitignored; without ``--pin`` nothing tracked is written.

``--pin`` also writes ``site/engine-digests.json``: the SHA-384 of the two
CanvasKit files the worker fetches from the CDN and runs, ``canvaskit.js``
(evaluated as a script) and ``canvaskit.wasm``, read from the npm package
just installed (npm checks the package against the registry's digest, and
jsDelivr serves an npm package's files unchanged).  The worker refuses either
file when its bytes do not hash to the digest recorded there.  The file is
generated: after a change to the CanvasKit pin, run ``--pin`` rather than
editing it; ``tests/test_site_load.py`` checks it against the fetched engine.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORKER = REPO / "site" / "worker.js"
OUT = REPO / "build" / "site-engine"
DIGESTS = REPO / "site" / "engine-digests.json"
#: The CanvasKit files the worker fetches and runs, under ``bin/``.
CANVASKIT_FILES = ("canvaskit.js", "canvaskit.wasm")


def pins(source: str | None = None) -> dict:
    """The versions and packages ``site/worker.js`` loads."""
    source = WORKER.read_text(encoding="utf-8") if source is None else source
    pyodide = re.findall(r'const PYODIDE_BASE = "(https://[^"]*/pyodide/v([^/"]+)/full/)";',
                         source)
    canvaskit = re.findall(r'const CANVASKIT_BASE = "https://[^"]*/canvaskit-wasm@([^/"]+)/bin/";',
                           source)
    packages = re.findall(r"const PACKAGES = \[([^\]]*)\];", source)
    if len(pyodide) != 1 or len(canvaskit) != 1 or len(packages) != 1:
        sys.exit("site/worker.js: expected one PYODIDE_BASE, one CANVASKIT_BASE "
                 "and one PACKAGES")
    return {"pyodide": pyodide[0][1], "pyodide_base": pyodide[0][0],
            "canvaskit": canvaskit[0],
            "packages": re.findall(r'"([^"]+)"', packages[0])}


def installed_version(modules: Path, name: str) -> str | None:
    manifest = modules / name / "package.json"
    if not manifest.is_file():
        return None
    return json.loads(manifest.read_text(encoding="utf-8")).get("version")


def wheels(modules: Path, packages: list[str]) -> list[dict]:
    """The lock entries of ``packages`` and everything they depend on."""
    lock = json.loads((modules / "pyodide" / "pyodide-lock.json")
                      .read_text(encoding="utf-8"))["packages"]
    seen: dict[str, dict] = {}
    todo = list(packages)
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen[name] = lock[name]
        todo.extend(lock[name].get("depends", []))
    return [seen[name] for name in sorted(seen)]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sri(data: bytes) -> str:
    """``data``'s SHA-384 in Subresource Integrity form, as the worker checks it."""
    return "sha384-" + base64.b64encode(hashlib.sha384(data).digest()).decode("ascii")


def digests(modules: Path) -> str:
    """What ``site/engine-digests.json`` holds for the engine in ``modules``."""
    bin_dir = modules / "canvaskit-wasm" / "bin"
    record = {
        "generated_by": "tools/fetch_site_engine.py --pin",
        "canvaskit-wasm": {
            "version": installed_version(modules, "canvaskit-wasm"),
            **{name: sri((bin_dir / name).read_bytes()) for name in CANVASKIT_FILES},
        },
    }
    return json.dumps(record, indent=2) + "\n"


def missing(out: Path) -> list[str]:
    """What is not in place at the pinned versions (empty when ready)."""
    want = pins()
    modules = out / "node_modules"
    gaps = [f"{name}@{version}" for name, version
            in (("pyodide", want["pyodide"]), ("canvaskit-wasm", want["canvaskit"]))
            if installed_version(modules, name) != version]
    if "pyodide@" + want["pyodide"] in gaps:
        return gaps + ["the package wheels"]
    for entry in wheels(modules, want["packages"]):
        path = modules / "pyodide" / entry["file_name"]
        if not path.is_file() or _sha256(path) != entry["sha256"]:
            gaps.append(entry["file_name"])
    return gaps


def _download(url: str, attempts: int = 3) -> bytes:
    """``url``'s body, through ``curl`` where there is one (it retries a
    transfer cut short), else through ``urllib``."""
    curl = shutil.which("curl")
    if curl is not None:
        return subprocess.run([curl, "-fsSL", "--retry", str(attempts), url],
                              check=True, capture_output=True).stdout
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                return response.read()
        except (OSError, http.client.HTTPException) as error:
            if attempt == attempts:
                raise
            print(f"  attempt {attempt} failed ({error}); retrying")
    raise AssertionError("unreachable")


def fetch(out: Path) -> None:
    want = pins()
    modules = out / "node_modules"
    specs = [f"{name}@{version}" for name, version
             in (("pyodide", want["pyodide"]), ("canvaskit-wasm", want["canvaskit"]))
             if installed_version(modules, name) != version]
    if specs:
        npm = shutil.which("npm")
        if npm is None:
            sys.exit("npm is not on PATH")
        out.mkdir(parents=True, exist_ok=True)
        subprocess.run([npm, "install", "--prefix", str(out), "--no-save",
                        "--no-package-lock", "--no-audit", "--no-fund", *specs],
                       check=True)
    for entry in wheels(modules, want["packages"]):
        path = modules / "pyodide" / entry["file_name"]
        if path.is_file() and _sha256(path) == entry["sha256"]:
            continue
        url = want["pyodide_base"] + entry["file_name"]
        print(f"fetching {url}")
        data = _download(url)
        digest = hashlib.sha256(data).hexdigest()
        if digest != entry["sha256"]:
            sys.exit(f"{entry['file_name']}: sha256 {digest}, the lock file "
                     f"says {entry['sha256']}")
        path.write_bytes(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=OUT,
                        help="directory to install into (default build/site-engine)")
    parser.add_argument("--check", action="store_true",
                        help="report what is missing and exit 1 if anything is")
    parser.add_argument("--pin", action="store_true",
                        help="also write site/engine-digests.json from the fetched engine")
    args = parser.parse_args(argv)
    if args.check and args.pin:
        parser.error("--check fetches nothing and writes nothing; drop --pin")
    want = pins()
    if not args.check:
        fetch(args.out)
    gaps = missing(args.out)
    if gaps:
        print("missing: " + ", ".join(gaps))
        return 1
    if args.pin:
        DIGESTS.write_text(digests(args.out / "node_modules"), encoding="utf-8")
        print(f"wrote {DIGESTS.relative_to(REPO).as_posix()}")
    print(f"ready: pyodide {want['pyodide']}, canvaskit-wasm {want['canvaskit']}, "
          f"packages {', '.join(want['packages'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
