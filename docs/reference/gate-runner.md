# Gate runner reference

How `run/gate.py` reuses recorded verdicts, how the shadow job runs a caller's rows without gating, and the scratch guard and budget monitor around them.

## The verdict cache

`run/gate.py run --store DIR` reuses a `pass` recorded under a check's cache key instead of running the check, so a record is trusted only when the runner itself wrote it.
Each row and each of its tool probes runs in a sandbox that cannot write `DIR`: macOS's `sandbox-exec` with a write denial on the store's real path, or bubblewrap (`bwrap`) elsewhere with the store bound read-only and the rest of the host as it was.
The runner writes a row's record after the row has exited, under the key it computed, and marks it `confined`.
It reads the store once, before any row or probe runs, and reuses a `pass` only from a record marked `confined: true`.
A store holding any record marked `confined: false` reuses nothing, because that row could have written any other line in it.
A row that leaves another directory at the store's path, by moving one of its ancestors, makes the run undecided (exit 2) with nothing recorded, since the store's device and inode are compared after every row.

A host whose sandbox will not start (inside another `sandbox-exec`, on Ubuntu 24.04 with its default AppArmor limit on user namespaces, or with neither tool) runs every row unconfined, prints `gate: no sandbox keeps the rows from the store`, reuses nothing and marks its records `confined: false`.
That costs the cache, never a verdict: every selected row runs, and the fold is unchanged.
`ci.yml` installs bubblewrap and lifts the AppArmor limit for the `shell` job, which runs `.ci/test-gate-runner.py`.

A store written before this rule holds no `confined` mark, so its records still fold but are never reused; the first run after the upgrade runs every row once.
The sandbox keeps a row from the store and nothing else: a process outside the runner, under the same account, can still write it, so a store shared with unconfined tools carries no provenance.
`run_one` and `probe` take the prior records and the sandbox's argv prefix as arguments, and default to no reuse and no sandbox, so a caller that drives them inside a box of its own never reuses a record that box's rows could have written.
`.ci/test-gate-runner.py` holds each control to a case that goes red without it.
The macOS profile also denies a rename of each of the store's ancestors, a rule bubblewrap has no counterpart for because its bind follows the directory, so that control's red proof runs on macOS only and prints a skip with that reason elsewhere; the case itself, that no forged record is reused, runs on both.

## The shadow job

`shared-gate-shadow.yml` runs a caller's `.github/gates.toml` through `run/gate.py` beside the caller's own check jobs and records what the runner decides, so the 14-day comparison of plan row P3a-M6 can be read later.
It gates nothing, in three places:

- `run/gate-shadow.sh` exits 0 whatever `run` and `fold` returned, and writes the outcome as `verdict=` in `shadow-verdict.txt`: `clear`, `shadow-red` (a shadow row failed), `refused` (a blocking row failed) or `undecided` (no registry, a bad one, a base that is not in the checkout).
- The runner step is `continue-on-error`.
- A caller keeps its shadow job out of the `needs` of its required status: `needs` reaches only jobs of the same file, so a caller puts the call in its own workflow file, as `gate-shadow.yml` does here.

The script exports the base it was given as `BASE_SHA` as well as `SHADOW_BASE`, so the `BASE_SHA` rows documented in the [merge safeguards](merge-safeguards.md) and [change rows](change-rows.md) references run as written; with no base (a first push) it is the all-zero value and a `git merge-base` probe records an `error`.

Each run uploads `$RUNNER_TEMP/gate-shadow` as the artifact `gate-shadow-<run id>-<attempt>`: `records.jsonl`, the logs, `fold.txt` and `shadow-verdict.txt`, which names the head.
The comparison is a head-by-head read of those artifacts against the caller's check runs on the same head; agreement on 99% of heads, and no head where the shadow was `clear` and an existing job failed as a defect, are the acceptance lines of study g1's M6.

The rows run on a stock `ubuntu-24.04` runner with `bash`, `git` and `python3` and nothing installed.
A row that needs another tool declares it under `tools`, and the runner records an `error` for it where the tool is absent; the bootstrap installs none, so a caller's tool-heavy jobs wait for an install step that this window does not add.
This repository's rows are the slice of ci.yml's `shell` job that needs only those three.

**Planted failure.**
`.ci/test-gate-shadow.py` plants a row that exits 1 in a fixture caller and runs the script under `bash -e`.
The script exits 0 and the record is `fail`; against a copy that propagates the runner's status, the same case fails.
A required check cannot go red from this job in any case, because the ruleset requires `checks` alone and `checks` needs only the jobs of `ci.yml`.

**Workflow files** (for the weekly batch): `.github/workflows/shared-gate-shadow.yml` and `.github/workflows/gate-shadow.yml`.
The other seven repositories each add one caller workflow file and a `.github/gates.toml` as a follow-up; none is changed here.

## The scratch rows

`run/scratch-guard.py [--tree-only] [--root DIR] -- COMMAND` runs a gate or a suite with `TMPDIR` set to a directory of its own, removes that directory afterwards, and refuses (exit 1) when a path is new under the tree or directly under the system temporary directory.
A run that cleans up writes only to `TMPDIR`, so that is the one place it may leave files; `.ci/test-scratch-guard.py` pins that a file in `TMPDIR` passes and a stray one beside it does not.
Build output and caches (`.git`, `node_modules`, `target`, `.venv`, `__pycache__`) are not walked, and only a new path counts, not a changed or removed one.
A shared `/tmp` has other writers, so a machine that is not a job's own passes `--tree-only`; the guard's cost on this tree is 0.05 s.

```toml
[[gate]]
id = "scratch-clean"
inputs = ["**"]
run = 'python3 "$GATES_DIR/run/scratch-guard.py" --tree-only -- bash .ci/check.sh shell'
shadow_since = 2026-10-19
```

Two registry rows (`scratch-guard-tree`, `scratch-guard-temp`) prove it.
It also found a defect while being built: five of the seven Python suites run under `.ci/check.sh shell` made a fixture directory with `tempfile.mkdtemp()` and never removed it, so each run left one entry in `TMPDIR` (measured 2026-10-19 with a private `TMPDIR`: `test-docs-truth`, `test-tool-gates`, `test-permissions-diff`, and the two suites of this change).
They now remove it, and the same measurement reads 0 for all seven.
The shell suites were not measured: `.ci/check.sh shell` takes about four minutes.
Under the guard such a leftover lands in the guard's own directory and is removed with it, so the guard names a write outside `TMPDIR` and does not name a suite that forgot to clean up inside it.

## The budget monitor

`run/budget-monitor.py --budgets FILE` prints, per budgeted gate step, the last three weeks' sample count, p50 and p95, computed from the Actions API with `gh api` alone and stored nowhere.
It stands in for the runner's timings until its records carry them fleet-wide; the docstring owns the file format and the exit status.
A series is a repository, workflow, job and optional step with a `budget_s`, for example pointback's `ci.yml`, job `check`, step `check`, 360.

- **ALARM** when the latest week's p95 is at or over 70% of the budget, which is how pointback's 12 s to 338 s climb would have been named on 2026-10-13, before the step hit its 6-minute timeout on 2026-10-15 (report 2.5; `.ci/test-budget-monitor.py` replays that table).
- **FIX** when the trailing-7-day p95 was at or over the budget itself on each of the last 14 days. The report then prints the title and body of the task to file; it files nothing.
- A series with no sample in the latest week prints `NO DATA` and exits 2, because silence is not a pass.
- A cancelled step is not a sample: a cancel ends a step early, so it says nothing about the budget.

The design says "fix task after 14 days over" without saying over what; this reads it as the budget itself and keeps the 70% line as the early alarm.
No workflow runs it: a scheduled run is the maintainer's to add in the weekly batch.
