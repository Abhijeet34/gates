# Tool rows reference

The pinned-tool gates (zizmor, actionlint, offline OSV-Scanner), how they are installed and what they cost.

## The tool rows

`run/tool-gates.py zizmor|actionlint|osv [root]` runs a pinned tool as a gate; its docstring owns the exit statuses.
It stands in for custom workflow rules and for an online advisory lookup (factory plan r5, "P3a-ROWS"); it never fetches anything.
A refusal that is not a finding exits 2 and prints `tool-gates: refused (TYPE)`, with TYPE one of `missing-tool`, `wrong-version`, `missing-database`, `stale-database`, `undecided` or `tool-error`, so a runner without the tool, or with an old database, cannot fold its row to a pass.

| Tool | Pin | Where the pin lives | Checked by |
| --- | --- | --- | --- |
| zizmor | 1.29.0 | `PINS` in `run/tool-gates.py` | `zizmor --version` before every run |
| actionlint | 1.7.12 (the latest release, 2026-03-30) | the same | `actionlint --version` |
| OSV-Scanner | 2.7.0 (12 days old on 2026-10-24) | the same | `osv-scanner --version` |

A runner row also lists the version probe under `tools`, so the runner's cache key moves with the pin.

**Install.**
Nothing here installs them; the `shell` job installs them for the `--real` cases (see "In CI" below).

```bash
uv tool install zizmor==1.29.0
curl -fsSLO https://github.com/google/osv-scanner/releases/download/v2.7.0/osv-scanner_linux_amd64
```

- `osv-scanner_linux_amd64` has sha256 `160c6253e2922e9e0a6a9771c5c4c40a4b3c6090b34a3cdd5e80c96cc2e4218b` and `osv-scanner_darwin_arm64` has `d4926ef8da134332543be276dff157e4c170f99ad91fc48e89448a8816bdf70b`, from the release's `osv-scanner_SHA256SUMS` (read 2026-10-24). Verify before `chmod +x`.
- From 2.7.0 a lockfile package entry with no `resolved` URL is treated as local and skipped, so it scans clean. The row refuses such an entry as `undecided` (see "What the rows do not read"), and a hand-written npm fixture that wants a finding needs `resolved`.
- actionlint 1.7.12 is the release tarball `actionlint_1.7.12_linux_amd64.tar.gz` (sha256 `8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8`) or `brew install actionlint` on the Mac.

**What the rows do not read.**
A change must not be able to silence the finding that gates it, so no row reads configuration from the tree under review:
zizmor runs with `--no-config --no-ignores`, which drops `zizmor.yml`, `.github/zizmor.yml` and inline `# zizmor: ignore` comments;
osv-scanner and actionlint run with `--config` and `-config-file` naming `policy/osv-scanner.toml` and `policy/actionlint.yaml` of this repository, which stops `osv-scanner.toml` (at the root or beside a lockfile) and `.github/actionlint.yaml` from being read;
osv-scanner also runs with `--no-ignore`, so a `.gitignore` that names a lockfile or its folder does not hide it from the scan.
Both files hold a comment and no ignore.
An ignore, when one is justified, is an entry in one of them with a reason, and adding one is a class-2 decision, which the owner's approval at the head carries because `.github/owner-verify.toml` lists `policy/` under `maintainer`.
The one relaxation zizmor honours is a `moving-ref` record of `policy/relaxations.toml` (see [The weakening guard](merge-safeguards.md#the-weakening-guard)): the row reads zizmor's `json-v1` output and drops an `unpinned-uses` finding only when a record covers that `uses:` value for `GITHUB_REPOSITORY`, read from `$GATES_DIR` as `run/weakening.py` reads it.
The verdict prints `tool-gates: unpinned-uses at .github/workflows/ci.yml:5 matches recorded policy first-party-shared-at-main` for each one dropped, and every other finding keeps the row red.
An `unpinned-uses` finding with `GATES_DIR` or `GITHUB_REPOSITORY` unset, or a policy file that fails its schema, is refused `undecided`; output that is not a JSON list of findings drops nothing.
zizmor judges the whole tree with no base, so it cannot tell a commit pin turned back into `@main` from a new reference; the `weakening-moving-ref` row refuses that one, so a caller runs both.
actionlint reads a project's config only inside a git repository, so a fixture tree needs a `.git` to show the bypass; `.ci/test-tool-gates.py --real` plants one, which osv-scanner's `.gitignore` cases need too.

A `package-lock.json` or `npm-shrinkwrap.json` entry that has a `version`, no `resolved` and no `link`, whether under a `node_modules/` key or in a v1 `dependencies` map at any depth, is refused `undecided`, naming the file and the entry, before osv-scanner runs.
A lockfile that cannot be read as JSON is refused the same way.
osv-scanner's exit 128 ("no package source") passes only on a tree with no file osv-scanner 2.7.0 parses by default (every name in `PACKAGE_SOURCES` in `run/tool-gates.py`, from its lockfile, sbom and directory presets); on a tree that holds one it is refused `undecided`.
Whether npm ever writes a registry package without `resolved` was not measured; if it does, that entry is refused until it is judged some other way.

**The offline database** is OSV's per-ecosystem `all.zip` under the directory `OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY` names.
The gate requires that variable, requires at least one `all.zip` in it, and refuses `stale-database` when the oldest is over 7 days old (`MAX_DB_AGE_DAYS`), which is the refresh cadence this assumes.
Refreshing is its own step, run where the network is allowed and never from the gate:

```bash
OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=$HOME/.cache/osv-db osv-scanner scan source --offline --download-offline-databases -r .
```

This was not run for this change: the sandbox it was built in answers 403 for `osv-vulnerabilities.storage.googleapis.com` (measured 2026-10-19), and `osv-scanner` exits 127 there rather than reporting a clean tree.
The cases here used a copy of an existing 2026-10-13 database (npm 218 MB, crates.io 3.6 MB) with the same layout.
A tree that uses an ecosystem the directory lacks is refused `missing-database`; `.ci/test-tool-gates.py --real` shows it with a `Cargo.lock` and an npm-only database.

**Measured on this machine** (arm64 macOS, 2026-10-19; the load average read 10 to 12 during the loaded runs, which is why they differ):

| Row | Wall time |
| --- | --- |
| `zizmor` over this repository's 8 workflows | 0.13 to 0.27 s (3 runs) |
| `actionlint` over the same | 0.08 to 0.09 s (3 runs) |
| `osv`, one lockfile, npm database | 6.5 to 6.8 s (3 runs, load not recorded, user CPU 6.6 s); 8.4 to 11.9 s (13 runs under load); 7.4 to 12.5 s with a `Cargo.lock` beside it (5 runs under load) |

The advisory row does not hold the 10-second pre-push budget by itself: it parses the whole 218 MB npm archive on every call, so it is CPU-bound and loses time to any other work running beside it.
The pre-push hook starts four gates together, so the row is only affordable when the push touches a lockfile.
`inputs` alone did not do that: the runner selects every row when a changed path is named by no row, so a change to a source file that no row names still ran the advisory row.
The row therefore carries `scoped = true` (`run/gate.py`, docstring), which keeps it out of an unnamed path and out of another file under `.github/`, and selects it for a changed lockfile or a change to the registry.
Measured 2026-10-19 on this machine, with the real osv-scanner 2.6.0 and the 218 MB npm database, three runs each of `gate.py run` over a registry holding this row and a `docs` row (load average 5 to 6.6):

| The change touches | Before (inputs only) | After (`scoped = true`) |
| --- | --- | --- |
| no lockfile (`src/app.py`, named by no row) | 6.82 to 7.14 s; the row runs | 0.12 s; the row is not selected |
| a lockfile | 6.87 to 7.17 s | 6.74 to 7.61 s |

A push that touches a lockfile still pays the whole row, which was 8.4 to 12.5 s under the heavier load above, so scoping removes the row from every other push and does not make a lockfile push fit.
Whether the hook should call it at all, or whether a smaller database (one ecosystem, or the advisories for packages in the lockfile) should be built at refresh time, is the maintainer's to decide; the figures are the input.
No base and no change still select a scoped row, because nothing is proved unaffected then, so a hook that calls the runner must pass a real base.

**Against the custom workflow rules.**
`.ci/test-workflow-policy.sh` bans eight shapes by `grep`.
zizmor 1.29.0, offline, on its default persona, flags 3 of them (measured 2026-10-19, one fixture workflow per shape):

| Planted shape | zizmor, default persona | zizmor, `--persona auditor` |
| --- | --- | --- |
| `pull_request_target` trigger | `dangerous-triggers` | same |
| `workflow_run` trigger, list form | `dangerous-triggers` | same |
| `secrets: inherit` | `secrets-inherit` | same |
| `runs-on: self-hosted`, and the label list | not flagged | `self-hosted-runner` |
| a named secret, and one beside `GITHUB_TOKEN` | not flagged | `secrets-outside-env` for both |
| `issue_comment` trigger | not flagged | not flagged |

So the premise that the planted refusals are mostly zizmor rules holds for 3 of 8 on the default persona and 7 of 8 on the auditor persona, which zizmor documents as accepting false positives.
Nothing is retired here.
The proposal for the weekly batch: keep `workflow-policy` for the five shapes zizmor does not cover, and drop only its `pull_request_target`, `workflow_run` and `secrets: inherit` lines once the zizmor row has been promoted out of shadow.
Running zizmor's auditor persona in place of the custom rule is the alternative; it needs a decision on its false positives first.
The row runs `--offline`, so zizmor's audits that need the GitHub API (known-vulnerable actions, impostor commits) do not run.

**Findings on this repository** (shadow rows are allowed to be red):

- `zizmor` exits 13 with 11 `artipacked` findings: each `actions/checkout` step lacks `persist-credentials: false`.
- `actionlint` passes. `run/tool-gates.py` handles the two valid features 1.7.12 does not know, and names the upstream issue that retires each: it reads `job.workflow_repository` and `job.workflow_sha` as `job.status`, another string of that context, so the rest of the value is still checked, and it accepts the `vulnerability-alerts` token scope at `read` or `none` only.

**The rows**, in a caller's `.github/gates.toml`, in shadow until the promotion rule in `run/gate.py` lets them block.
The advisory row's `database` probe prints the day and each database file's size and mtime, so a verdict is reused only within a day and only against the database it was judged on.

```toml
[[gate]]
id = "workflow-zizmor"
inputs = [".github/workflows/**"]
tools = { zizmor = "zizmor --version" }
run = 'python3 "$GATES_DIR/run/tool-gates.py" zizmor .'
shadow_since = 2026-10-19

[[gate]]
id = "workflow-actionlint"
inputs = [".github/workflows/**"]
tools = { actionlint = "actionlint --version" }
run = 'python3 "$GATES_DIR/run/tool-gates.py" actionlint .'
shadow_since = 2026-10-19

[[gate]]
id = "advisories-osv"
inputs = ["**/*lock.json", "**/*lock.yaml", "**/*.lock", "**/go.mod", "**/requirements*.txt"]
scoped = true
tools = { osv = "osv-scanner --version", database = 'python3 "$GATES_DIR/run/tool-gates.py" osv-stamp' }
run = 'python3 "$GATES_DIR/run/tool-gates.py" osv .'
shadow_since = 2026-10-19
```

`.ci/test-tool-gates.py` runs these rows through `run/gate.py` against stub tools and folds each to `shadow`.
Nine registry rows (`workflow-zizmor`, `workflow-zizmor-moving-ref`, `workflow-actionlint`, `advisories-osv`, `advisories-osv-undecided`, `advisories-osv-undecided-v1`, `advisories-osv-unscanned`, `advisories-osv-stale`, `tool-missing`) prove the script by execution with stub tools, because the `gates-proof` job installs none of the real ones.

**In CI.**
The `shell` job installs the three pinned tools, with the checksums above, and downloads an npm-only database, then `.ci/check.sh` runs `.ci/test-tool-gates.py --real` when `CI` is set; a bare checkout runs the stub cases only, because a skip on a missing tool would pass the same way.
The download step and the `--real` run in CI were not run for this change, since the sandbox it was built in cannot reach the database host.
By hand, with the pinned binaries on `PATH`:

```bash
OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=$HOME/.cache/osv-db python3 .ci/test-tool-gates.py --real
```

No workflow calls `run/tool-gates.py` itself.
