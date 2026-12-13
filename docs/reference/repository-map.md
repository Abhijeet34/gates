# Repository map reference

Which path of this repository holds which gate, and the page that documents it.

## What is here

| Path | What it is |
| --- | --- |
| `.githooks/pre-push`, `.gitleaks.toml` | The repository-local secret gate and the canonical rules. Callers also receive `system-maintenance/git-hooks/commit-msg` and `pre-commit` in `.githooks/`, and extend `pre-commit` through `.githooks/pre-commit.local`. Callers carry byte copies, distributed by `.ci/gitleaks/sync.sh`, and extend the gate through a tracked, executable `.githooks/pre-push.local`, which it runs last. |
| `system-maintenance/git-hooks/` | The machine-wide hooks deployed to `~/.git-hooks` by `install.sh`, including the watermark, exposure and signature gates, which its pre-push runs concurrently. Its `README.md` owns the design and the measurements. |
| `.github/workflows/shared-*.yml` | Reusable workflows: `secret-scan`, `watermark-scan`, `dependency-advisories`, `guard-generated-files`, `instruction-truth`, `gate-shadow`, and `light-scans`, which runs `dependency-advisories`, `instruction-truth` and `watermark-scan` in one job. Each is a bootstrap; see [Pinning](shared-workflows.md#pinning). |
| `run/` | What each bootstrap runs from the locked gates commit: `lock.sh`, which decides that commit, and one script per gate. |
| `run/gate.py` | The gate runner: selects a repository's gates from its `.github/gates.toml` and the diff, keys each verdict by the gate's inputs, records verdicts and folds them with review and docs verdicts, and keeps a shadow row from blocking until it earns promotion; its docstring owns the contract. `gate-shadow.yml` runs it in shadow on this repository; see [The shadow job](gate-runner.md#the-shadow-job). |
| `run/gate-shadow.sh` | The shadow job's script: runs the runner and its fold on the caller's checkout, writes `shadow-verdict.txt`, and exits 0 whatever the gates decided; see [The shadow job](gate-runner.md#the-shadow-job). |
| `run/docs-truth.py`, `.github/docs.toml`, `policy/docs/` | The five document rules (owner and reader, commands, byte budget, em dash, shape), the template of each doc kind that `shape` reads, and this repository's own owner and reader list; see [The documentation rows](documentation-rows.md#the-documentation-rows). |
| `run/tool-gates.py`, `policy/` | The pinned-tool gates (zizmor, actionlint, offline OSV-Scanner) and the gates-owned configuration they read instead of the tree's; see [The tool rows](tool-rows.md#the-tool-rows). |
| `run/ui-gates.py`, `run/ui-gates.mjs` | The UI rows: axe accessibility and Linux pixel baselines in a pinned Chromium; see [The UI rows](ui-rows.md#the-ui-rows). |
| `run/pr-text.py` | The pull request text scan over a title and body read as JSON on stdin; see [The text rows](pull-request-rows.md#the-text-rows). |
| `run/pr-conventions.py` | The pull request convention: title, body and head branch, read from a `pull_request` event; see [The convention rows](pull-request-rows.md#the-convention-rows). |
| `run/scratch-guard.py` | The scratch guard, which runs a gate or suite and refuses a file it left behind outside its own `TMPDIR`; see [The scratch rows](gate-runner.md#the-scratch-rows). |
| `run/change-gates.py` | The contract, migration and fact rows over a change, read from a caller's `.github/changes.toml`; see [The change rows](change-rows.md#the-change-rows). |
| `run/review.py` | The review rows: a finder session on a model other than the author's, then a verifier pass that must reproduce each blocking finding before it blocks, each seat within its token and time budget, with a Haiku router checked by a rule floor and a veto rule that settles disagreement; see [The review rows](review-rows.md#the-review-rows). |
| `run/corpus.py`, `corpus/` | The seeded corpus for the design, licence and release reviews and the runner that counts what a review row catches and what it flags on it; see [The seeded corpus](review-rows.md#the-seeded-corpus). |
| `run/lens-eval.py`, `corpus/lens/` | The role lenses: `kind = "lens"` rows a routed review assigns to its finders, the thirteen seed rows, and the ablation eval that measures each lens with and without itself; see [The role lenses](review-lenses.md#the-role-lenses). |
| `run/critic.py`, `run/critic-eval.py`, `corpus/critic/` | The critic lens: one seat on another model writes the strongest counter-case to a decision request or a study and re-derives two numbers it rests on, and the gate holds it when a number does not survive; the eval measures each seat on planted wrong numbers, planted one-sided requests and their clean twins; see [The critic lens](review-lenses.md#the-critic-lens). |
| `run/weakening.py`, `policy/relaxations.toml` | The weakening guard: a change that relaxes its tests, workflows or branch rulesets against the base, unless a recorded policy covers it; see [The weakening guard](merge-safeguards.md#the-weakening-guard). |
| `run/record-approval.py` | The record-approval check: a change to `policy/relaxations.toml` passes only with the maintainer's approving review at its head; see [The record-approval check](merge-safeguards.md#the-record-approval-check). |
| `run/owner-verify.py`, `verifier/` | The verifier's judge, which decides `owner-verify` from the base's tier list, and the content of the admin-only `verifier` branch that runs it with the verifier App's key; see [The owner-verify judge](verifier.md#the-owner-verify-judge) and [The verifier branch](verifier.md#the-verifier-branch). |
| `run/seats.py`, `run/seats-eval.py`, `corpus/seats/` | The review seats: two model seats that stand in for the owner's review of a safeguard path in the tier list's `verified` list, run by the verifier branch's `review` job, and their acceptance run on planted weakenings, plain and steered; see [The review seats](verifier.md#the-review-seats). |
| `run/licence.py` | The licence row: dependency and vendored-file licences against a caller's `.github/licence-policy.toml`; see [The licence row](licence-row.md#the-licence-row). |
| `run/budget-monitor.py` | The gate budget monitor: prints each budgeted step's weekly p50/p95, the alarm and the fix task text; see [The budget monitor](gate-runner.md#the-budget-monitor). |
| `bin/gates.py`, `bin/rollout.toml` | `gates bump` and `gates rollback`, which move callers' locks; see [Bumping](shared-workflows.md#bumping). |
| `.ci/` | The contract test for each gate script, the gitleaks rule and allowlist suites, and `check.sh`, which runs all of them. |
