# Project agent memory

This file is the project's committed home for project-intrinsic agent knowledge: build, test, release, architecture, and sharp-edge notes that should travel with the code.

- **This repository was cut from `Abhijeet34/automation` at `10ff49e1759885c60b8fe56be46ce16db4ac22af` as a history-free snapshot.**
  The private `automation` repository holds the history and the dated records these files cite; a reference here to a measurement's date is the pointer into that history.
- **This repository is public, so tracked text, tests included, names no private repository, run id, local path, machine identifier or security-alert count; `exposure-scan.py` refuses the last two on a push.**
  A comment states the finding and its date, never where it was measured; a test plants such a value by reading it from the machine or assembling it at run time, and `system-maintenance/git-hooks/README.md`, "The exposure gate", owns the rules.
- **`gitleaks dir .` in `.ci/check.sh` scans ignored directories too**, so an untracked log quoting a fixture value fails `secrets` locally while CI passes.
  Validate in a clean clone before reading that failure as the branch's.
- **Each `shared-*.yml` is a bootstrap; the gate is a `run/` script it runs from a checkout of `job.workflow_repository` at the commit the caller's `.github/gates.lock` (absent here) names, or at `job.workflow_sha` when there is none.**
  `run/lock.sh` decides that commit and owns the controls; README.md, "Pinning", owns the design.
  Logic belongs in `run/`, which a lock bump moves, while YAML moves only with a workflow-file pin bump.
  From a private repository that checkout answers `Not Found` with the caller's token (measured 2026-09-16), so the bootstraps need this repository to be public for any other repository to use them.
- **Every `run/` script runs on the runner as `bash -e`, so its contract test runs it with `bash -e`.**
  Under `-e` a failing command substitution aborts on the assignment, so an `rc=$?` on the following line never runs, and a `grep` that matches nothing takes the step down under `pipefail`.
- **`.gitleaks.toml`, `.githooks/pre-push`, and `commit-msg` and `pre-commit` of `system-maintenance/git-hooks/` (synced into `.githooks/`) are compared byte for byte with gates at the locked commit, not by digest.**
  Changing any of them means re-running `.ci/gitleaks/sync.sh` over every clone that tracks `main`, or those callers go red on their next pull request; a locked caller moves its copies with its lock.
  A caller extends the hook through a tracked, executable `.githooks/pre-push.local` (absent here) or `.githooks/pre-commit.local` (absent here), never by editing its copy; `system-maintenance/git-hooks/README.md` owns the contract.
- **`system-maintenance/git-hooks/README.md` owns the machine-wide hook design; read it before changing a rule, an exemption or the scope.**
- **`gitleaks git` exits 0 and reports "no leaks found" when it scanned nothing, and counts only commits it read a patch from.**
  `.githooks/pre-push` refuses a scan that counts fewer commits than its own `rev-list`; `.ci/gitleaks/test-pre-push.sh` pins that.
- **Merging a change to anything `install.sh` deploys does not put it in service on this machine; `system-maintenance/git-hooks/install.sh check` after the merge is what shows it.**
  A sandboxed agent shell cannot run `deploy` (`~/.git-hooks` and `~/.gitconfig` answer `Operation not permitted`, and nothing half-lands); that write is deliberately not granted, so the deploy is a one-off unsandboxed act with the fleet confirmed idle.
- **Every workflow file is held to three properties by `.ci/test-workflow-policy.sh`**: no `pull_request_target`, `workflow_run` or `issue_comment` and no `self-hosted` anywhere in the file, comments included, and no secret but `GITHUB_TOKEN`.
  Reword a comment rather than weakening the match: the list form `on: [push, workflow_run]` is why it matches words, not keys.
- **A skipped job satisfies a required status check**, so `checks` must never skip on a pull request; `.ci/checks-verdict.sh` allows no skip and `.ci/test-checks-verdict.sh` fails when a job in `ci.yml` is missing from `checks.needs`.
- **A fixture repository sets `GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null`, or `core.hooksPath` runs the global hooks inside it.**
  `test-global-hooks.sh` alone runs bare, because it deploys into a throwaway `HOME` whose global config it writes.
- **Every gate has a `.ci/gate-registry.toml` row with executable `red` and `clean` inputs, a `run` and a `finding`, which `.ci/check.sh gates-proof` executes; its comment there owns the verdicts.**
  It also fails on an unregistered gate file or a test no suite runs.
  Adding a workflow, hook, `run/` file or `.ci` script means adding its row in the same commit; a git-lfs shim or an installer goes under `[[exempt]]` with a reason.
- **`bin/gates.py bump` and `rollback` move a caller's `.github/gates.lock` (absent here); README.md, "Bumping", owns the design and `bin/rollout.toml` the stages.**
  `createCommitOnBranch` keeps a modified file's mode but adds every new file `100644` (measured 2026-10-16), so a caller missing a synced hook is refused and needs one `sync.sh` push first.
  `.ci/test-bump.py` runs it against fixture callers through `.ci/fixtures/gh-stub.py`, which models that; change both together.
- **The machine-wide pre-push starts its four gates together and prints each one's output whole; a new gate is a `start` line in `system-maintenance/git-hooks/pre-push` plus a `PAYLOAD` row in `install.sh`, in the order its comment gives.**
  `signature-check` refuses an unsigned commit pushed to `refs/heads/main` only, so a fixture that pushes `main` through the deployed hooks must sign its commits (`test-global-hooks.sh` sets `commit.gpgsign`) and a gates-proof input pushes a branch.
  `system-maintenance/git-hooks/README.md`, "The gates run together" and "The signature check", owns the design.
- **`run/gate.py` reads a caller's `.github/gates.toml` (here run in shadow by `gate-shadow.yml`), a registry separate from `.ci/gate-registry.toml`, which proves the gate files this repository ships.**
  Its docstring owns the fold and the promotion of a shadow row; `.ci/test-gate-runner.py` re-runs each case with its control removed, so moving a mutation's anchor text fails the suite until the anchor follows.
- **`run/permissions-diff.py` refuses any change to security design 7.2's protected surface, its own `SURFACE` and an existing Security row of `.ci/gate-registry.toml` included; its docstring owns what it reads and README.md, "The permissions-diff gate", the mapping.**
  Changing a Security row or a workflow token therefore needs a class-2 decision once a caller promotes the gate out of shadow.
- **`verifier/` runs nowhere on `main`: it is the content of the admin-only `verifier` branch, which the maintainer moves with its `activate.sh`.**
  `.ci/test-workflow-policy.sh` does not read its workflow, which holds the App key's environment; `.ci/test-verifier.py` holds it to stricter rules, and README.md, "The verifier branch", owns its invariants.
- **`run/seats.py` writes the judge's `--review` for a `verified` path: both seats must approve, a hold needs no proof, and an undecided review writes nothing, so the path falls to the owner.**
  The `review` job alone reads `CLAUDE_CODE_OAUTH_TOKEN`, and `verifier/review.sh` pins the CLI by sha512; a CLI or seat-model change re-records with `run/seats-eval.py --record` live before it lands. README.md, "The review seats", owns the rule and the measurement.

## Maintaining this file

Keep this file for knowledge useful to almost every future agent session in this project.
Do not repeat what the codebase already shows; point to the authoritative file or command instead.
Prefer rewriting or pruning existing entries over appending new ones.
When updating this file, preserve this bar for all agents and keep entries concise.
