# Contributing to plcc-ng

This builds on the [ourPLCC developer guide](https://github.com/ourPLCC/dev/blob/main/CONTRIBUTING.md); read that first. Below is what's specific to this repo, and where it differs.

For architectural context, see [dev-docs/specs/2026-04-12-multi-lang-pipeline.md](dev-docs/specs/2026-04-12-multi-lang-pipeline.md) (architectural spec).

## Where this repo differs from the org guide

Nowhere at present. Two leftovers from before the org guide are history, not
deviations: [dev-docs/plans/](dev-docs/plans/) and the `*-plan.md` files in
[dev-docs/specs/](dev-docs/specs/) are kept plans, and older spec filenames
carry an issue number. Merged specs are frozen, so they stay; add no new ones
of either kind.

## Development environment

Open the repo in its devcontainer, on a Linux, macOS, or Windows host or in a
Codespace. Nothing runs on the host. The container mounts two named volumes
that every ourPLCC container on the machine shares: `ourplcc-dev` at
`/workspaces/dev` and `ourplcc-change-requests` at
`/workspaces/change-requests`. When it is created and each time it starts,
[bin/install/shared-clones.bash](bin/install/shared-clones.bash) clones
[ourPLCC/dev](https://github.com/ourPLCC/dev) and
[ourPLCC/change-requests](https://github.com/ourPLCC/change-requests) into
them if they are not there yet, and brings `dev`'s `main` up to date. If a
clone fails, say because you are offline, the container still starts; once
you are online, run that script again, then
[bin/install/backlog.bash](bin/install/backlog.bash), which installs the
version `dev` pins and is skipped when a clone fails. If only that install
fails, say offline after a rebuild, rerun just that script. The container points
the `backlog` CLI at the tracker through `BACKLOG_CWD`. In the tracker, this repo's `project` value is `plcc-ng`. Old
plcc-ng issue numbers still resolve: `#160` is `CR-160`.

You push from inside the container, through `gh`, with a token of your own
(in a Codespace, with the token GitHub gives it). A checkout whose `origin` is
an SSH URL works too: the container rewrites GitHub SSH URLs to HTTPS, since it
has no SSH agent.
Setting up that token, pushing tracker changes with `dev`'s `bin/push.bash`, what the
container cannot do, and moving from the old host clone of `dev` are in the
org guide's
[Working in a devcontainer](https://github.com/ourPLCC/dev/blob/main/CONTRIBUTING.md#working-in-a-devcontainer).

On a Windows host, open the repo with VS Code's **Dev Containers: Clone
Repository in Container Volume**: bind mounts from Windows are slow, and a
Windows clone commits a new script without its executable bit (mark it with
`git update-index --chmod=+x`). It also speeds up macOS hosts. It is optional
on both.

[AGENTS.md](AGENTS.md) imports files from `../dev`. Claude Code loads imports
from outside the repo only once they are approved, and until then skips them
without an error, so agents never load the org guide. It does not reliably ask
for that approval, and the approval lives in `~/.claude.json`, which a rebuild
discards. So the container approves them when it is created, by running
[bin/install/claude-imports.bash](bin/install/claude-imports.bash). To check,
run `/memory` in a session and confirm it lists `ORG-AGENTS.md` and both
`CONTRIBUTING.md` files. If they are missing, quit every Claude Code session,
since a running one can overwrite `~/.claude.json`, then run the script and
start a new session.

Keep each import in `AGENTS.md` on its own line with nothing after the path:
Claude Code reads an import up to the next whitespace, so `@file.md,` looks
for a file named `file.md,` and silently skips it.

## Common commands

All operational commands live in [bin/](bin/). **Before writing a new script, check [bin/](bin/) first — the script you need probably already exists.**

### Build

| Command | What it does |
|---|---|
| [bin/build/package.bash](bin/build/package.bash) | Run `pdm install` and `pdm build` to produce a wheel in `dist/`. Self-installs `pdm` if missing. |

### Install helpers

| Command | What it does |
|---|---|
| [bin/install/pdm.bash](bin/install/pdm.bash) | Install `pdm` via pip if not already on PATH. Idempotent. |
| [bin/install/bats.bash](bin/install/bats.bash) | Install the pinned `bats` version under `~/.local/` if not already present. Idempotent. |
| [bin/install/shared-clones.bash](bin/install/shared-clones.bash) | Clone `ourPLCC/dev` and `ourPLCC/change-requests` into the shared volumes if missing, point the tracker's hooks at `dev`'s, and fast-forward `dev`'s `main` when `dev` is a clean checkout of `main`. Run by the devcontainer on creation and on every start. Idempotent. |
| [bin/install/backlog.bash](bin/install/backlog.bash) | Install the `backlog` version pinned in `/workspaces/dev/.backlog-version`. With `--check`, only warn when the installed version differs (run on every start). Idempotent. |
| [bin/install/claude-imports.bash](bin/install/claude-imports.bash) | Approve [AGENTS.md](AGENTS.md)'s imports from `../dev` in `~/.claude.json`. Run by the devcontainer on creation. Idempotent. |

### Test

| Command | What it does | When to use |
|---|---|---|
| [bin/test/units.bash](bin/test/units.bash) | Run Python unit tests via pytest (wrapped as `pdm test`). Accepts pytest args, e.g. `bin/test/units.bash src/plcc/cmd/make_test.py`. Fastest tier. | **TDD inner loop.** Run this on every edit. |
| [bin/test/commands.bash](bin/test/commands.bash) | Run black-box CLI tests (`tests/bats/commands/`) for individual commands exercised through their installed entry points. Covers both Level 0 primitives and Level 2 orchestrators (see architectural spec §5–6). Accepts an optional path to narrow to one file or subdirectory, e.g. `bin/test/commands.bash tests/bats/commands/plcc-make.bats`; defaults to the whole tier. | After finishing a command's unit tests, verify its CLI contract. |
| [bin/test/integration.bash](bin/test/integration.bash) | Run adjacent-pair pipeline tests (`tests/bats/integration/`). Accepts an optional path to narrow to one file or subdirectory; defaults to the whole tier. | After touching a stage that sits next to another in the pipeline. |
| [bin/test/e2e.bash](bin/test/e2e.bash) | Run end-to-end pipeline tests (`tests/bats/e2e/`). Accepts an optional path to narrow to one file or subdirectory; defaults to the whole tier (excluding the Java corpus and Haskell roundtrip, see below). | After changes that could affect the whole pipeline. |
| [bin/test/docs.bash](bin/test/docs.bash) | Run the documentation example tests: the `tests/docs/` identity checks, then the `tests/bats/docs/` behavior tier. Accepts an optional path to narrow to one bats file. | After editing any runnable example in `docs/`. |
| [bin/test/functional.bash](bin/test/functional.bash) | Run all functional tiers (units + commands + integration + e2e + docs). Does NOT include the Haskell roundtrip (see below). Accepts an optional path; it is routed to whichever single tier owns it (a `tests/bats/<tier>/...` path runs only that tier, anything else is treated as a pytest path and runs only `units.bash`) instead of running all five tiers in full. | Before pushing. |
| [bin/test/e2e_haskell_roundtrip.bash](bin/test/e2e_haskell_roundtrip.bash) | Run the slow Haskell full-build roundtrip test (`tests/bats/e2e/haskell_roundtrip.bats`). Invokes `cabal build` and can take several minutes on a cold cache. | After changes to the Haskell emitter, runtime, or Haskell-specific fixtures. |
| [bin/test/packaging.bash](bin/test/packaging.bash) | Build a wheel, install it into a throwaway venv, verify all entry points resolve, and run a smoke test against the installed package. | After changes to `pyproject.toml`, entry points, or packaging layout. |
| [bin/test/all.bash](bin/test/all.bash) | Run `functional.bash` then `e2e_haskell_roundtrip.bash` then `packaging.bash`. | Full local pre-push check including the Haskell roundtrip. |

### Test output cache

All test scripts cache their output to `/tmp` so agents and tools can grep results without re-running the suite. The cache is keyed on git state (`git rev-parse HEAD` + `git status --porcelain` + `git diff HEAD` + the contents of untracked files) plus the script's own arguments, and is invalidated automatically whenever the working tree, HEAD, any file's content, or the arguments passed to the script changes — so narrowing to a different path is always a cache miss the first time, never a stale replay of a different path's result.

| Command | What it does |
|---|---|
| [bin/test/cache/stats.bash](bin/test/cache/stats.bash) | Print a hit/miss/skip summary, overall and per-script. |
| [bin/test/cache/clear.bash](bin/test/cache/clear.bash) | Remove all cached test output files from `/tmp`. |
| [bin/test/cache/clear-stats.bash](bin/test/cache/clear-stats.bash) | Clear the cache statistics log. |

**Environment variable:** set `PLCC_NO_TEST_CACHE=1` to bypass the cache for a single run — the test suite runs live and the cache is neither read nor written (the run is still logged as a skip in the stats).

**When the cache helps:**

- Grepping test output after a run without re-running the suite.
- Quickly re-running a script to check something when you know the code hasn't changed.
- Agents that call a test script multiple times to inspect different slices of output.

**When to bypass the cache (`PLCC_NO_TEST_CACHE=1`):**

- When you want to force a fresh run regardless of git state (e.g. after changing a fixture file that git doesn't track, or when debugging a flaky test).
- In CI — the variable is set automatically for all test steps.
- When you suspect the cache is stale and `bin/test/cache/clear.bash` is more than you need.

### Docs

| Command | What it does |
|---|---|
| [bin/docs/serve.bash](bin/docs/serve.bash) | Serve the documentation site locally with live reload via `mkdocs serve`. |
| [bin/docs/build.bash](bin/docs/build.bash) | Build the site with `--strict` against `mkdocs-strict.yml`, so a broken link or a nav entry pointing at a missing file fails instead of warning. Run it before pushing a change that adds, renames, moves, or deletes a page. The config drops the `kroki` plugin, so the check needs no network. |

### Release

| Command | What it does |
|---|---|
| [bin/release/extract-changelog.bash](bin/release/extract-changelog.bash) | Print the `CHANGELOG.md` section for a version. Used by the release workflow for GitHub Release notes. |
| [bin/release/verify.bash](bin/release/verify.bash) | Verify a published release: PyPI has the version, the GitHub Release exists, versioned docs are deployed, and the package installs from PyPI and passes the smoke test. See [dev-docs/release-sop.md](dev-docs/release-sop.md). |

## TDD inner loop

plcc-ng is built test-first.

1. Write a failing test in the appropriate tier (see below).
2. Run [bin/test/units.bash](bin/test/units.bash) and confirm the failure.
3. Write the minimal code to make it pass.
4. Run [bin/test/units.bash](bin/test/units.bash) again and confirm the pass.
5. Commit.

[bin/test/units.bash](bin/test/units.bash) runs in seconds and is the tightest feedback loop available. Keep it green at every commit.

The same narrow-and-rerun pattern applies to bats-covered work: [bin/test/commands.bash](bin/test/commands.bash), [bin/test/integration.bash](bin/test/integration.bash), [bin/test/e2e.bash](bin/test/e2e.bash), and [bin/test/docs.bash](bin/test/docs.bash) all accept an optional path to a single file or subdirectory, so you can narrow to the bats test you're iterating on instead of rerunning the whole tier.

## Test tiers

Tests are organized into tiers by scope. Each tier has its own directory and its own runner. Put a new test in the narrowest tier that can exercise what you are testing.

| Tier | Location | Scope |
|---|---|---|
| **Unit** | Alongside the code under test in `src/`, named `<module>_test.py` (pytest) | A single Python function, class, or module in isolation. No subprocesses. Must run in milliseconds. This is where most tests live. Co-locating the test with the code it tests keeps the two in sync and makes the test the first thing a reader sees when opening a module's directory. |
| **Commands** | `tests/bats/commands/` | A single command exercised as a black box via its installed entry point. Stdin/stdout/exit-code contract. Level 2 orchestrators live here too even though they internally compose other commands — what distinguishes this tier is that only one installed command is invoked per test. |
| **Integration** | `tests/bats/integration/` | Adjacent pipeline stages composed together (e.g. `plcc-tokens` piped into `plcc-trees`). Exercises the contract between two stages. |
| **End-to-end** | `tests/bats/e2e/` | The full pipeline from spec file to final output, via `plcc-make` or equivalent orchestrator. Exercises the whole system against a fixture. |
| **Docs** | `tests/bats/docs/` (behavior) and `tests/docs/` (identity) | A runnable specification from `docs/`, run through the commands its page documents and diffed against the output the page shows. The identity half asserts the page's fenced block and every documented output block are still byte-identical to the fixture that was run. Coverage is fixture-by-fixture, not yet every page — see below. |
| **Packaging** | [bin/test/packaging.bash](bin/test/packaging.bash) | Builds a wheel, installs it into a fresh venv, and verifies entry points and a smoke test. Catches `pyproject.toml` regressions. |

Rules of thumb:

- If a unit test can cover it, write a unit test.
- Reach for a bats tier only when the contract you are verifying is at the CLI boundary, spans multiple commands, or depends on installed entry points.
- If you are tempted to skip a test tier during active development, don't. Either migrate it to a tier that still passes, or delete it. Indefinite skips rot.

### Temporary files in bats tests

Bats tests never call `mktemp`. Name paths under `BATS_TEST_TMPDIR` instead:

```bash
setup() {
    WORK_DIR="${BATS_TEST_TMPDIR}/work"
    mkdir -p "${WORK_DIR}"
    SPEC_JSON="${BATS_TEST_TMPDIR}/spec.json"
}
```

Bats creates that directory per test, and removes it (along with every other
test's) when the whole run ends, whether the tests pass or fail, so tests need
no cleanup code — no `teardown()`, no `trap`, no trailing `rm`. Use `bats
--no-tempdir-cleanup` to keep the files while debugging.

`BATS_TEST_TMPDIR` requires bats 1.4.0 or later; on an older runner it is unset
and paths under it silently resolve outside the sandbox. Every bats file
therefore declares the floor as its third line, after the shebang and a blank
line:

```bash
#!/usr/bin/env bats

bats_require_minimum_version 1.5.0
```

`tests/bats/commands/bats-temp-dirs.bats` enforces both rules.

## Before writing a new script

Check [bin/](bin/) first. If a script there does what you need, use it. If one almost does what you need, prefer extending or parameterizing it over writing a parallel script. New scripts belong in [bin/](bin/) with a `.bash` extension, `set -euo pipefail`, and absolute-path resolution via `SCRIPT_DIR`/`PROJECT_ROOT` — match the existing style.

## Documentation conventions

Section headings in `docs/` use sentence case: capitalize only the first word and proper names (e.g. `## Arguments and options`, not `## Arguments and Options`). This applies to all heading levels.

### Documentation examples

A covered runnable specification in `docs/` has a fixture directory under
`tests/fixtures/docs/` holding the spec, its input, and the output each
documented command produces. [bin/test/docs.bash](bin/test/docs.bash) runs the
fixture through the real commands and asserts both the output and a zero exit
status, then asserts the page's fenced code block and each output block it shows
are byte-identical to the fixture.

Six fixtures are covered today: the Python and Java tabs of `quick-start.md`,
`language-guide/index.md`, and `language-guide/examples.md`. Not yet covered are
the four quick-reference specifications in `language-guide/languages/*.md` — all
complete and copy-and-run, so all able to drift unnoticed.

The `UNCOVERED` allowlist in `tests/docs/example_block_test.py` names each
uncovered page, why it is exempt, and **how many** `%%%` fences it holds today. A
test fails if a page grows a runnable specification that is in neither the
`MANIFEST` nor that allowlist — and, because of the count, also if a page already
on the allowlist grows one. So an exemption covers the fences that existed when it
was written, not the page in perpetuity: adding an example anywhere in `docs/`
forces you either to give it a fixture or to raise the count and say deliberately
that it is unguarded.

A page's fenced block and its fixture are one artifact stored in two places, and
so are a page's output blocks and the fixture's `expected-*` files. Change both
in the same commit or the identity check fails — including when a `src/` change
makes a command's output legitimately different, which has to be reflected on
the page as well as in the fixture. To add an example, add the fixture first,
register it in the `MANIFEST` in `tests/docs/example_block_test.py`, and write
the page from it.

Compare the command's full output, not just a substring of it, and assert the
exit status too. A Python or JavaScript `_run()` that prints instead of
returning still puts the expected text on stdout — but under the 2.0.0 contract
it also puts `plcc-rep`'s specification error there, on stdout rather than
stderr, so exact equality against the expected file fails on the extra lines.
The exit-status assertion is cheap defense in depth on top of that, and catches
a nonzero exit whose output happens to match.

The usage line on each command page is a copy too:
`tests/docs/usage_line_test.py` compares it with the one in the command's
`--help`, so change both together.

A page's examples are only half of what can break. Adding, renaming, moving, or
deleting a page can leave a nav entry or a link pointing at nothing, which
`mkdocs build` reports as a warning and otherwise ignores. Run
[bin/docs/build.bash](bin/docs/build.bash) to turn those warnings into a failure
before pushing; the same script is the `Build docs strictly` step in
`.github/workflows/docs-tests.yml`.

The identity check departs from the co-location rule above in two ways, both
deliberate. It lives in `tests/docs/` rather than beside a module in `src/`,
because it tests documentation rather than a `src` module and must not ship in
the wheel. And because `pdm test` runs bare `pytest` with no `testpaths`
restriction, the units tier collects it too — so it runs in both tiers. That is
kept on purpose: it means documentation drift is caught by the fastest tier.
Do not add pytest config to suppress the second run.

## Branches and CI

Everything merges directly to `main`; there is currently no shared
integration branch.

The CI workflow skips automatically for pull requests that touch only `dev-docs/`, `docs/`, top-level `*.md` files, `mkdocs.yml`, or `mkdocs-dev.yml` — no `[skip ci]` annotation needed.
