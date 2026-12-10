# Releasing

How to publish a release as a **fresh repository without history**: the tracked tree at the release commit, as one first commit. Every step below was run against a scratch export of 0.1.0; the commands are the ones that ran.

## 1. Before exporting, in this checkout

* The tree is clean and `HEAD` is the release commit.
* The version is the release's own: between releases `pyproject.toml` and `src/phene_type/__init__.py` carry the next version with a `.dev0` suffix (0.2.0.dev0 after 0.1.0), and the release commit drops the suffix in both, turns the README's opening from the unreleased tree to the release, and renames `CHANGELOG.md`'s "Unreleased" heading to the version (`tests/test_api.py` holds the version, pyproject and the README's opening together).
* The owner has signed the specimen sheets of every shipped build (`python tools/specimen_signoff.py`, then look, then sign — the owner only). Sheets are signed here, once per release: a change between releases writes the sheets and its what-moved images for review (`tools/rerecord.py`) and signs nothing, so the sign-off test reads red for every build whose outlines moved since the last release until this step. `.venv/bin/pytest -m release -q` must pass with **no** failure; the sign-off test is the one that stays red until then.
* The fast suite passes, `.venv/bin/python tools/regenerate_all.py` reads every stage IDENTICAL, and `phene-type validate`, `ledger --gate` and `evidence` are clean.
* The tier-2 baseline is re-taken at the release: `.venv/bin/python tools/record_population_gates.py --rebaseline <version>` (needs the reference fonts), so the next release's medians are held to this one's less the tolerance (`docs/TEST-PLAN.md`, decision of 2026-12-05).

## 2. Export and make the first commit

```
REL=$(git rev-parse HEAD)
mkdir ../phene-type-0.1.0
git archive --format=tar "$REL" | tar -x -C ../phene-type-0.1.0
cd ../phene-type-0.1.0
git init -b main
git add -A
git commit -s -m "PheneType 0.1.0"
```

`git archive` takes exactly the tracked files, so nothing gitignored comes along: no reference font, no per-face artifact, no build output, no virtual environment. Nothing the tree needs is lost with them — the export runs the fast suite, the release checks and the regeneration runner with no font on disk (step 3).

Sign the first commit (`-s`, CONTRIBUTING's DCO rule); the single copyright holder, Lumination Labs, is the author of record (`code@luminationlabs.com`).

The same result in place, which is how 0.1.0 was made: bundle the old history into the gitignored `history/` directory (`git bundle create history/pre-release-history.bundle --all`, then `git bundle verify`), commit the release tree as a parentless commit (`git commit-tree HEAD^{tree}`), and point `main` at it. The bundle is local and is never pushed.

## 3. Check the export before pushing

In the new directory, with a virtual environment of its own:

```
python3.12 -m venv .venv && .venv/bin/pip install -c constraints.txt -e '.[dev,eval]'
.venv/bin/pytest -q                       # the fast suite, fontless
.venv/bin/pytest -m release -q            # the release checks
.venv/bin/python tools/regenerate_all.py --stages d,e,f,g
```

The repository's own never-rules, each checked by the suite on the new history:

* **No font binary is tracked.** `tests/test_publication_guards.py` (fast suite), and CI's `provenance-guard` job, which walks every object in the history. On a one-commit repository the history is the tree, so the job checks exactly the files the export contains.
* **No absolute machine path.** `tests/test_doc_status.py` reads every file `git ls-files` names, so run it **after** the first commit.
* **No reference-font name outside `refdata/fonts.yaml`.** `tests/test_face_names.py` (fast suite). It is strict: every file git would publish is scanned -- the refdata artifacts, `docs/research/`, `.gitignore`, the CI workflow and `LICENSING.md` included -- for every spelling the manifest gives a face (key, family, the name in a family's parentheses, file name and stem), and any hit outside the manifest fails. A tracked artifact that points at one face writes the manifest's neutral id (`face-NN`); the ignore rules and CI's `provenance-guard` work by font format and by reading the manifest's paths, so neither spells a face. The wheel and the sdist carry the manifest and no other file that names a face.

The reference fonts are not in the export and are not needed for any of the above. To run the `slow` selection or `regenerate_all.py --full` there, fetch them into it with `.venv/bin/python tools/fetch_fonts.py` (and place the two proprietary ones by hand, `--drop-ins`).

## 4. The URL

The repository is `https://github.com/luminationlabs/phene-type`. Two places name it: `README.md` (`git clone` under "Install") and `pyproject.toml`'s `[project.urls]` table. `site/index.html` links to it too, and `tools/build_site.py` refuses to build if that link is not the `Homepage` in `pyproject.toml`. The playground is published at `https://luminationlabs.github.io/phene-type/` by the `site` and `publish` jobs of `.github/workflows/ci.yml`, which run on a push to `main` (or a manual run on `main`) only after every check job in that workflow has passed, and deploy only a commit that is still the tip of `main`. They need Pages' source set to "GitHub Actions" in the repository's settings, once; `README.md` links to it.

## 5. What carries over unchanged

* **The sign-off.** `tests/fixtures/specimen-signoff.json` records each shipped build by the digest of its charstrings, not by a commit, so a signature made in this repository holds in the export byte for byte; the release test reads it the same way there.
* **The tier record and the build digests** (`tests/fixtures/ population-gates.json`, `build-digests.json`) are likewise content-keyed.
* **Commit hashes do not.** Docs and commit messages that cite a hash from this history point at nothing in the new repository. They are historical notes and are left as written.
