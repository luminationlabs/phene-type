#!/usr/bin/env python3
"""Fetch every open face ``refdata/fonts.yaml`` names, and verify it.

This is the open half of the drop-in contract:

    python tools/fetch_fonts.py         # put every fetchable face in place
    <copy the two proprietary files in by hand — `--drop-ins` prints how>
    phene-type fonts check              # prove the tree is the right tree

This tool DISCOVERS NOTHING.  A tool that walked upstream metadata to find a
face could not be re-run to reproduce a corpus: upstream moves, and a
rediscovered face is a different file.  Every URL, every archive member, every instancer location
and both digests are read out of the manifest, so a fetch either reproduces
the exact bytes the population's numbers came from or refuses and says why.

The three ways it can refuse
----------------------------
``already there and different``
    A file at the target path whose digest is not the manifest's is **never
    overwritten**.  It may be a newer release the tree deliberately holds, or
    a half-written download; either way, silently replacing it would destroy
    the one piece of evidence that says the tree is not reproducible.
    ``--force`` overwrites deliberately.
``source drift``
    The download's digest is not the manifest's ``fetch.sha256``.  Upstream
    re-tagged, a CDN served something else, or a mirror is stale.  Nothing is
    written; the face is reported with both digests.
``instancer drift``
    The download is right but the instantiated result draws something else.
    Forty-four of these faces are variable fonts pinned to a static instance,
    so the bytes that come out depend on the ``fontTools`` doing the pinning.
    Reported distinctly from source drift because the fix is different — match
    the version, not the URL.

    Note what this is NOT.  A re-pinned instance is *always* different from
    the stored file at the whole-file digest, because ``fontTools`` stamps
    ``head.modified`` with the clock at pinning time and the stored files
    carry the original fetch's reading of it.  Nothing can reproduce that, so
    the manifest carries a second digest over the file with those fields
    zeroed, and a rebuild that matches it is written and reported as
    ``rebuilt``.  Only a rebuild that misses *that* digest is drift.

Hosts
-----
Egress may be filtered.  Every failure is attributed to its host, and the run
ends with a per-host table naming the hosts that refused and the reason, so a
blocked CDN reads as "this host is blocked" and not as forty failed faces.
``mirrors.ctan.org`` round-robins over volunteer mirrors and some of them fail
the TLS handshake, so named fall-back mirrors are kept.

Usage::

    python tools/fetch_fonts.py                     # everything not in place
    python tools/fetch_fonts.py --only KEY,KEY      # these manifest keys
    python tools/fetch_fonts.py --force             # re-fetch what is present
    python tools/fetch_fonts.py --dry-run           # say what it would do
    python tools/fetch_fonts.py --drop-ins          # print the manual half
"""
from __future__ import annotations

import argparse
import hashlib
import io
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path
from typing import Sequence
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from phene_type import fonts as manifest_module   # noqa: E402
from phene_type.model.population import write_face_index  # noqa: E402

#: ``mirrors.ctan.org`` is a redirector, not a host: it hands out a volunteer
#: mirror and some of those present a chain the client will not accept.  These
#: are the named fall-backs.
CTAN_MIRRORS = (
    "https://mirrors.ctan.org",
    "https://mirror.ctan.org",
    "https://ftp.fau.de/ctan",
    "https://ctan.math.illinois.edu",
)

#: What a filtering proxy, a DNS block and a refused TLS handshake look like in
#: curl's stderr.  Matching is only used to LABEL a failure in the host table --
#: an unmatched failure is still reported, just as "failed" rather than
#: "blocked" -- so a wrong guess here costs a word and never a fetch.
_BLOCKED = re.compile(
    r"could not resolve|couldn't resolve|connection refused|blocked|"
    r"403 forbidden|407 proxy|proxy|denied|tunnel|ssl|tls|certificate",
    re.I)


class FetchError(RuntimeError):
    """A download that did not happen, with the host it did not happen on."""

    def __init__(self, url: str, reason: str) -> None:
        super().__init__(reason)
        self.url = url
        self.host = urlparse(url).netloc
        self.reason = reason

    @property
    def looks_blocked(self) -> bool:
        return bool(_BLOCKED.search(self.reason))


def curl(url: str, *, timeout: int = 180) -> bytes:
    """Download *url*, raising :class:`FetchError` with curl's own reason.

    ``--globoff`` because a variable font's filename carries ``[axes]``, which
    curl would otherwise read as a glob; the brackets are percent-encoded so
    the request line stays valid either way.
    """
    safe = url.replace("[", "%5B").replace("]", "%5D")
    try:
        result = subprocess.run(
            ["curl", "-sSL", "--fail", "--globoff", "-m", str(timeout), safe],
            capture_output=True)
    except FileNotFoundError:                       # pragma: no cover
        raise FetchError(url, "curl is not installed") from None
    if result.returncode != 0:
        reason = result.stderr.decode("utf-8", "replace").strip()
        raise FetchError(url, reason or f"curl exit {result.returncode}")
    return result.stdout


def curl_retry(url: str, *, tries: int = 3) -> bytes:
    """:func:`curl` with the CTAN mirror fall-backs and a retry."""
    candidates = [url]
    if url.startswith("https://mirrors.ctan.org"):
        tail = url[len("https://mirrors.ctan.org"):]
        candidates = [base + tail for base in CTAN_MIRRORS]
    last: FetchError | None = None
    for _ in range(tries):
        for candidate in candidates:
            try:
                return curl(candidate)
            except FetchError as error:
                last = error
    assert last is not None
    raise FetchError(url, last.reason)


# ---------------------------------------------------------------------------
# archives
# ---------------------------------------------------------------------------

_ARCHIVE_CACHE: dict[str, Path] = {}


def archive_dir(url: str, kind: str) -> Path:
    """Download an archive once per run and return its extracted directory.

    Five of the manifest's archives hold two faces each; downloading nine
    megabytes twice to get two files out of it is the kind of waste that turns
    a fetch into a thing nobody re-runs.
    """
    cached = _ARCHIVE_CACHE.get(url)
    if cached is not None:
        return cached
    data = curl_retry(url)
    target = Path(tempfile.mkdtemp(prefix="phene-fonts-"))
    buffer = io.BytesIO(data)
    if kind == "zip":
        with zipfile.ZipFile(buffer) as archive:
            archive.extractall(target)
    elif kind in ("tar.gz", "tgz", "tar"):
        with tarfile.open(fileobj=buffer) as archive:
            archive.extractall(target)
    else:
        raise FetchError(url, f"unknown archive kind {kind!r}")
    _ARCHIVE_CACHE[url] = target
    return target


def archive_member(url: str, kind: str, pattern: str) -> bytes:
    """The bytes of the one member matching *pattern*.

    Shortest path wins when more than one matches.  Several source archives
    ship the same basename at
    the top level and again under a packaging directory
    (``fonts/truetype/...``); the shallow one is the release, the deep one is
    a distro copy, and the manifest's digest is over the release.
    """
    root = archive_dir(url, kind)
    rx = re.compile(pattern)
    hits = sorted((p for p in root.rglob("*") if p.is_file()
                   and rx.search(str(p.relative_to(root)))),
                  key=lambda p: len(str(p)))
    if not hits:
        raise FetchError(url, f"no archive member matching {pattern!r}")
    return hits[0].read_bytes()


# ---------------------------------------------------------------------------
# instancing
# ---------------------------------------------------------------------------

def instantiate(data: bytes, location: dict[str, float]) -> bytes:
    """Pin a variable font to *location* exactly as the manifest records it.

    ``updateFontNames=False``: the stored files carry the variable family's
    own name records, so a pinned 400 instance can still call itself whatever
    the variable master's default instance was called, which is why the
    manifest's ``family:`` comes from the fetch tables and its
    ``version:``/``style:`` from the file.  Changing that here would change
    every stored digest.
    """
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    font = TTFont(io.BytesIO(data))
    if "fvar" not in font:
        raise ValueError("manifest declares an instance for a static font")
    pinned = instancer.instantiateVariableFont(
        font, dict(location), inplace=False, updateFontNames=False)
    out = io.BytesIO()
    pinned.save(out)
    return out.getvalue()


# ---------------------------------------------------------------------------
# the run
# ---------------------------------------------------------------------------

def fetch_one(entry, target: Path, *, force: bool, dry_run: bool) -> str:
    """Put one face in place.  Returns a one-word outcome."""
    if target.is_file():
        digest = manifest_module.sha256_of(target)
        if digest == entry.sha256:
            return "ok"
        if manifest_module.content_sha256(target) == entry.content_sha256:
            return "already-rebuilt"
        if not force:
            print(f"  KEEP {entry.key}: {entry.path} is a DIFFERENT face and "
                  f"was not overwritten")
            print(f"       want {entry.sha256}")
            print(f"       got  {digest}")
            print("       (and it is not a rebuild: the content digests "
                  "differ too)")
            print("       re-run with --force to replace it deliberately")
            return "kept"
    if dry_run:
        print(f"  WOULD {entry.key} <- {entry.fetch.url}")
        return "would"

    fetch = entry.fetch
    if fetch.is_archive:
        data = archive_member(fetch.url, fetch.archive, fetch.member)
    else:
        data = curl_retry(fetch.url)

    got = hashlib.sha256(data).hexdigest()
    if got != fetch.sha256:
        print(f"  DRIFT {entry.key}: the source is not what the manifest "
              f"recorded (nothing written)")
        print(f"        {fetch.url}")
        print(f"        want {fetch.sha256}")
        print(f"        got  {got}")
        return "source-drift"

    outcome = "fetched"
    if fetch.instance:
        try:
            data = instantiate(data, dict(fetch.instance))
        except Exception as error:                  # pragma: no cover
            print(f"  FAIL {entry.key}: instancer: {error}")
            return "failed"
        if hashlib.sha256(data).hexdigest() != entry.sha256:
            content = manifest_module.content_sha256_bytes(data)
            if content != entry.content_sha256:
                import fontTools
                print(f"  DRIFT {entry.key}: the download is right but pinning "
                      f"it to {dict(fetch.instance)} does not reproduce the "
                      f"stored face (nothing written)")
                print(f"        want content {entry.content_sha256}")
                print(f"        got  content {content}")
                print(f"        this fontTools is {fontTools.version}; the "
                      f"stored file was built by another one, and the "
                      f"difference is NOT confined to head's timestamps")
                return "instancer-drift"
            # Expected, and not a defect: the stored file carries the original
            # fetch's clock reading in head.modified and nothing can reproduce
            # it.  Everything the derivations read is identical.
            outcome = "rebuilt"

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(target)
    return outcome


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="fetch the open faces refdata/fonts.yaml names")
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--only", default=None,
                        help="comma-separated manifest keys")
    parser.add_argument("--force", action="store_true",
                        help="overwrite a file whose digest does not match")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--drop-ins", action="store_true",
                        help="print the manual half of the contract and exit")
    args = parser.parse_args(argv)

    try:
        manifest = manifest_module.load_manifest(args.manifest)
    except FileNotFoundError as absent:
        print(f"fetch_fonts: no manifest at {absent}", file=sys.stderr)
        return 1

    manual = [e for e in manifest if e.fetch is None]
    if args.drop_ins:
        print(f"{len(manual)} face(s) this tool cannot fetch:\n")
        for entry in manual:
            print(f"{entry.key}  ({entry.licence})")
            print(f"  {entry.family} {entry.style}, {entry.version}")
            print(f"  goes at: {entry.path}")
            if entry.licence_note:
                print(f"  licence: {entry.licence_note}")
            obtain = entry.obtain or {}
            if obtain.get("ships_with"):
                print(f"  ships with: {obtain['ships_with']}")
            if obtain.get("system_path"):
                print(f"  system path: {obtain['system_path']}")
            if obtain.get("windows_path"):
                print(f"  on Windows: {obtain['windows_path']}")
            if obtain.get("steps"):
                print(f"  {obtain['steps']}")
            print()
        return 0

    only = [k.strip() for k in args.only.split(",")] if args.only else None
    try:
        wanted = manifest.select(only)
    except KeyError as error:
        print(f"fetch_fonts: {error}", file=sys.stderr)
        return 1

    outcomes: dict[str, list[str]] = {}
    failures: list[tuple[str, FetchError]] = []
    fetchable = [e for e in wanted if e.fetch is not None]
    print(f"fetch_fonts: {len(fetchable)} fetchable face(s) of "
          f"{len(wanted)} selected, into {manifest.root}")
    for entry in fetchable:
        target = manifest.resolve(entry)
        try:
            outcome = fetch_one(entry, target, force=args.force,
                                dry_run=args.dry_run)
        except FetchError as error:
            print(f"  FAIL {entry.key}: {error.host}: "
                  f"{error.reason.splitlines()[-1][:160]}")
            failures.append((entry.key, error))
            outcome = "failed"
        outcomes.setdefault(outcome, []).append(entry.key)
        if outcome in ("fetched", "rebuilt"):
            print(f"  GET  {entry.key} -> {entry.path}"
                  + ("   (rebuilt: head timestamps differ, outlines identical)"
                     if outcome == "rebuilt" else ""))

    for directory in _ARCHIVE_CACHE.values():
        shutil.rmtree(directory, ignore_errors=True)

    if not args.dry_run:
        # The tag-table cache read beside the fonts, generated
        # from the manifest so the two cannot disagree (gitignored; see
        # phene_type.model.population.write_face_index).
        index = write_face_index(manifest.root / "refdata")
        print(f"  IDX  {index.relative_to(manifest.root)}")

    print()
    for name in ("ok", "already-rebuilt", "fetched", "rebuilt", "would",
                 "kept", "source-drift", "instancer-drift", "failed"):
        if outcomes.get(name):
            print(f"{name:16s} {len(outcomes[name])}")

    if failures:
        print("\nhosts that did not answer:")
        hosts: dict[str, list[tuple[str, FetchError]]] = {}
        for key, error in failures:
            hosts.setdefault(error.host, []).append((key, error))
        for host, rows in sorted(hosts.items()):
            label = ("BLOCKED or unreachable" if any(e.looks_blocked
                                                     for _, e in rows)
                     else "failed")
            print(f"  {host}: {label}, {len(rows)} face(s)")
            print(f"    {rows[0][1].reason.splitlines()[-1][:200]}")
            print(f"    {', '.join(sorted(k for k, _ in rows))}")

    if manual and not args.dry_run:
        print(f"\n{len(manual)} face(s) still need a human: "
              + ", ".join(e.key for e in manual)
              + "  (python tools/fetch_fonts.py --drop-ins)")
    print("\nnow run: phene-type fonts check")

    bad = sum(len(outcomes.get(name, ())) for name in
              ("failed", "source-drift", "instancer-drift", "kept"))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
