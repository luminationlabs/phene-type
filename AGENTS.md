# Working agreements

For any agent or contributor making changes here. `README.md` says what the project is, `CONTRIBUTING.md` how to install, test and send a change, and `docs/STATUS.md` lists the documentation in reading order. **What is queued is `docs/PLAN.md`** — read it before starting work.

## One change at a time

A change has one subject, states its rule before it looks at the numbers, and lands complete. Two subjects in one change means neither can be reverted alone.

## Verify by running things, not by asserting them

* The fast suite: `.venv/bin/pytest`. Before publishing, `-m release` too.
* `python tools/regenerate_all.py` — every stage must read IDENTICAL, or the difference is the result and is reported with what moved.
* A change that claims to move no glyph proves it: `python tools/f7_report.py --drafts` reports no difference.
* Pin what varies. Name the renderer, the genome and the seed in every comparison rather than relying on a command's defaults.
* A re-read in the same process proves nothing: the corpus and the population are cached, so rewriting an input and reading it back passes by construction.

## Never

* **Never commit a font binary.** None is tracked and none ever was; CI checks the whole history, not just the tip.
* **Never name a reference font outside `refdata/fonts.yaml`** — not in source, tests or documentation. Refer to a font by its role.
* **Never hand-edit a generated file.** If a tool can produce the number, the tool is the source; regenerate and compare.
* **Never write an absolute machine path into a tracked file.**
* **Never write what a person said into a tracked file or a commit message** — no quoted or paraphrased instructions or review comments. Record the decision as a rule, with its date and its numbers.

## Plain vocabulary

Two coined words, and only two: a **genome** is a style file and the **ledger** is the table of population measurements. Everything else uses ordinary typographic or software terms — `docs/GLOSSARY.md` is the map, read before naming anything new.
