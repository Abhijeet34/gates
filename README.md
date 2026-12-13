# gates

The fleet's push and merge gates: secret and watermark scans, machine-wide git hooks, and shared CI workflows.

The fleet is the maintainer's own set of GitHub repositories, and any other repository can call the same gates.
On a machine, the hooks refuse a push that carries a secret or a machine-detectable origin mark; in CI, six reusable GitHub Actions workflows re-check the same things.
Every gate runs from a checkout of this repository at one pinned commit, so a caller carries no copy of a scanner.

## Requirements

`bash`, `git` and Python 3.11 or newer.
The pre-push hook also needs `gitleaks` on `PATH`, and refuses every push without it.

## Install

```bash
system-maintenance/git-hooks/install.sh deploy   # this checkout -> ~/.git-hooks
system-maintenance/git-hooks/install.sh check    # report drift, exit 1 if any
.ci/gitleaks/sync.sh --check <clone>...          # drift in each clone's synced copies and core.hooksPath
```

Deploying is one way on purpose.
`~/.git-hooks` runs on every commit and push, so nothing copies live content back into this repository.

## Usage

Every gate is a script you can run on its own.
The pull request text scan reads a title and body as JSON on stdin:

```bash
echo '{"title": "docs: tidy the guide", "body": "A seamless change."}' | python3 run/pr-text.py
```

```text
pr-text: body:1: slop-phrase: "seamless"
pr-text: 1 finding(s) in the pull request text
```

It exits 1 on a finding, 0 when the text is clean and 2 when it cannot decide.
In CI, a caller runs the gates through a shared workflow pinned to a release commit:

```yaml
jobs:
  secret-scan:
    uses: Abhijeet34/gates/.github/workflows/shared-secret-scan.yml@<40-hex commit> # v1
```

## Documentation

Each reference page covers one family of gates, and [Repository map](docs/reference/repository-map.md) says which path holds which gate.

- [Shared workflows](docs/reference/shared-workflows.md): calling a workflow, the token permissions it needs, pinning it to one gates commit with `.github/gates.lock`, and moving that lock with `bin/gates.py bump`.
- [Gate runner](docs/reference/gate-runner.md): how `run/gate.py` reuses a recorded result, runs a caller's rows in shadow (recorded, never blocking), refuses a gate or suite that leaves a file outside its own temporary directory, and watches each step's time budget.
- [Merge safeguards](docs/reference/merge-safeguards.md): refusing a change that relaxes its own tests, workflows or rulesets, and the approval a recorded relaxation needs.
- [Verifier](docs/reference/verifier.md): the `owner-verify` judge, the admin-only `verifier` branch that runs it, and the two model reviewers that stand in for the owner's review of a safeguard path.
- [Documentation rows](docs/reference/documentation-rows.md): the five document rules of `run/docs-truth.py` and the per-kind templates in `policy/docs/`.
- [Tool rows](docs/reference/tool-rows.md): zizmor, actionlint and offline OSV-Scanner, pinned and run offline.
- [UI rows](docs/reference/ui-rows.md): axe accessibility and Linux pixel baselines in a pinned Chromium.
- [Pull request rows](docs/reference/pull-request-rows.md): the title and body text scan and the title, body and branch convention.
- [Change rows](docs/reference/change-rows.md): contract snapshots, immutable migrations and superseded facts, declared in `.github/changes.toml`.
- [Review rows](docs/reference/review-rows.md): model code review with a finder, a verifier that must reproduce each blocking finding, and the seeded corpus that counts what they catch.
- [Review lenses](docs/reference/review-lenses.md): the role checklists a finder is given, and the critic that tests the numbers a decision request rests on.
- [Licence row](docs/reference/licence-row.md): dependency and vendored-file licences against a caller's policy.
- [Run the checks](docs/how-to/run-the-checks.md): `.ci/check.sh`, its suites and the tools each one needs.

## Contributing, security and support

- [CONTRIBUTING.md](CONTRIBUTING.md) says how to propose a change, and [AGENTS.md](AGENTS.md) holds this project's own build, check and sharp-edge rules; [Run the checks](docs/how-to/run-the-checks.md) is how to run them.
- [SECURITY.md](SECURITY.md) gives the private route for reporting a vulnerability, never an issue.
- [SUPPORT.md](SUPPORT.md) says where a bug report, a feature request or a question goes, and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) applies in every project space.

## Licence

Licensed under the Apache License 2.0; see `LICENSE` and `NOTICE`.
