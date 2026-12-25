# Shared workflows reference

How a caller runs the seven reusable workflows, pins them to one gates commit, and moves that pin.

## Calling a workflow

```yaml
jobs:
  secret-scan:
    uses: Abhijeet34/gates/.github/workflows/shared-secret-scan.yml@<40-hex commit> # v1
```

A caller pins a release commit; one still at `@main` runs what `main` holds, exactly as it did before the workflows became bootstraps.
A caller cannot move a commit pin on its own, which was measured on 2026-09-17 in a private caller.
Its `GITHUB_TOKEN` was refused on every write that touches `.github/workflows/`: `git push` and the contents API answered `refusing to allow a GitHub App to create or update workflow ... without workflows permission`, and the git data API answered `Resource not accessible by integration`.
That token also could not open a pull request, because the repository's Actions setting forbids it (`GitHub Actions is not permitted to create or approve pull requests`).
It can dispatch the caller's own workflows, and a dispatched run puts its `checks` result on the commit it ran on, so the write is the only missing piece.
A pinned `uses:` therefore needs a writer that already holds workflow write, such as Dependabot's `github-actions` updater, whose pull requests do receive the caller's checks.
A reusable workflow runs in the caller's checkout with the caller's token, so a caller grants whatever the workflow reads: `shared-dependency-advisories.yml` needs `vulnerability-alerts: read` plus the `contents: read` its pull-request dependency compare uses.
The advisories judge counts an alert as fixed by a pull request when the dependency compare shows the package removed with that GHSA, at the alert's own manifest and adding no version still carrying it.
For an alert filed against a `package.json`, whose npm changes the compare lists under the lockfile only, a `package-lock.json`, `npm-shrinkwrap.json`, `yarn.lock` or `pnpm-lock.yaml` in the same directory stands in; a lockfile in another directory, or any other manifest type, gets no such credit (measured 2026-10-25 on pointback PR 139).
`shared-secret-scan.yml` compares `.gitleaks.toml`, `.githooks/pre-push`, `.githooks/commit-msg` and `.githooks/pre-commit` byte for byte with this repository at the locked commit, so a caller whose synced copy has drifted fails until `.ci/gitleaks/sync.sh <clone>` is re-run.
Every gate runs from a checkout of this repository, never from the caller's tree, so a caller carries no copy of a scanner and a copy it does carry is never the one run.

`shared-light-scans.yml` runs the steps of `shared-dependency-advisories.yml`, `shared-instruction-truth.yml` and `shared-watermark-scan.yml` in one job, for a caller that runs all three on the same events.
GitHub bills each job rounded up to the minute, and each of the three takes well under one (medians of 10, 8 and 25 seconds, measured 2026-12-14), so the fold bills one minute where the three bill three.
Each scan runs once the lock is resolved, whatever an earlier scan did, and the job takes `shared-dependency-advisories.yml`'s inputs and needs its `vulnerability-alerts: read` grant.
`.ci/test-light-scans-workflow.sh` fails when the fold's steps, permissions or inputs drift from the three workflows, which stay for callers that run one alone.
A caller's ruleset that requires one of their contexts, such as `watermark / watermark scan`, keeps calling that workflow, because the fold posts one context of its own.

## Pinning

Each shared workflow is a bootstrap.
It holds what has to live in a workflow file: the trigger, the token's `permissions:`, the runner and the checkouts.
The gate itself is a script under `run/`, run from a checkout of this repository at one commit, so a lock bump can change what a gate checks but never what token it runs with.

That commit is the one the caller's `.github/gates.lock` names, or the bootstrap's own commit (`job.workflow_sha`) when the caller has no lock.
A caller at `@main` with no lock therefore runs exactly what it ran before the split, and a caller can pin the bootstrap before it gains a lock.

```text
# .github/gates.lock: one gates commit; `#` starts a comment.
<40-hex commit>
```

The pin is a commit with a `# vN` comment, because Dependabot's `github-actions` updater proposes a new commit and rewrites the comment from the `vN` tags this repository cuts.
A release is a tag on a commit of `main` whose `checks` run is green.
A pull request's run posts `checks` on its own head, not on the commit the merge makes, so a merge commit has none until CI is dispatched on it: `gh workflow run ci.yml --ref main`, then, once that run's `checks` passes on the commit `main` held, `gh release create vN --target <that commit> --generate-notes`.
`run/lock.sh` reads only the latest `checks` run, so nothing scheduled may post one, and `ci.yml` has no schedule.
There is no weekly secret scan either: `ci.yml`'s `secrets` job scans the full history with the pinned gitleaks and `.gitleaks.toml` on every pull request, and only a pull request can change any of the three, so a scheduled rerun could only repeat its answer.
Nothing ancestry-checks the bootstrap pin itself, so a tag that moved would have Dependabot propose an arbitrary commit; tags are never moved.

`run/lock.sh` decides whether the commit may run, before anything from it does, and refuses:

| Control | Refused when | Red fixture |
| --- | --- | --- |
| Ancestry | the lock names a commit that `refs/heads/main`, fetched by name, does not contain. GitHub serves any commit of the fork network by its sha, so the lock's own sha is never fetched. | `lock-imposter` |
| Green checks | the commit has no `checks` run from GitHub Actions (app 15368), or its latest one is not `success`. | `lock-checks` |
| Bundling | a pull request changes the lock and anything but the lock and the synced copies. | `lock-bundled` |
| Author | a pull request changes the lock and its author is not a `<login> <id>` line of `run/bump-identity` on gates `main`. | `lock-author` |
| Downgrade | a pull request moves the lock to a commit that does not descend from the base's, unless it is exactly the lock the base's lock replaced on its first-parent history (a rollback). | `lock-downgrade`, `lock-rollback` |
| Drift | the caller's synced copies differ from gates at the locked commit (`run/secret-scan/verify.sh`). | `lock-drift` |

Adding or removing the lock is a lock change: a removal moves the lock to the bootstrap's own commit, and passes only as a bump would.
The bump identity is read from `main` rather than from the caller or the lock, because the pull request under judgement must not name its own author as authorised.
It is bound by numeric id as well as login, because a login is claimed by whoever registers an App of that name first; with no line there, every lock change is refused.
It names the builder App, `hw-bodhi[bot]`, which every factory branch push also used until the factory was retired on 2026-12-06 and which other agent work still uses, so the author control separates the builder from a person, Dependabot or a fork, not one builder task from another; the other controls and the merge review are what hold against a builder token used for the wrong lock.

The green-checks call uses the caller's `GITHUB_TOKEN` against this public repository.
That a caller's token granted only `contents: read` can read these check runs is not yet measured from another repository; if it cannot, the lock is refused, never trusted.

## Bumping

```bash
export GATES_ROLLOUT=~/rollout.toml  # the stages and their callers
bin/gates.py bump v2                 # open each lock bump the rollout allows today
bin/gates.py rollback my-app         # move one caller's lock back one step
```

`bump` walks the stages in the file `GATES_ROLLOUT` names, which is the only place a caller list or a hold period is written.
That file is kept in a private repository, because this one is public and the list names private callers; with the variable unset or the file unreadable, both commands refuse before any call.
A stage opens once every repository of the stage before it has the release merged on its default branch, with every check run on that merge commit and on the pull request head it merged passing, and that stage's `hold_days` have passed since the last of those merges: canaries on day 0, the fleet from day 2, products from day 7.
The head's runs count only when it holds exactly the files that merged; without them a caller whose CI runs on pull requests alone, and so has no run on the merge, would hold its stage shut for good.
It is safe to re-run: a caller already at or past the release is reported, an open bump pull request is left alone, and a stage still holding prints when it opens.

For each caller it opens, it mints the builder App's token for that one repository (`app-token builder --repo <r>`), scoped to contents and pull requests write, checks read, never workflows, clones the default branch, and builds the bump commit locally in two steps.
First the lock alone, judged by `run/lock.sh` from the caller's own bootstrap pin exactly as the pull request's CI will judge it, so nothing from the release runs until it is proved on gates `main` with a green `checks` run and the token's identity is the bump identity.
Then the release's `.ci/gitleaks/sync.sh`, run without any token, and `run/lock.sh` and `run/secret-scan/verify.sh` again, which refuse a release that writes more than the lock and the copies.
Only then does it write to GitHub: a branch `gates-lock/<commit>` at the base, one `createCommitOnBranch` commit carrying exactly those files, and the pull request.
The commit is GitHub's own, so it is signed by `web-flow` and verified, and its author is the builder App; it is fetched back and refused, with its branch deleted, unless it is verified, by that author, and has the tree that was judged.

`rollback` moves a caller's lock to the one its last lock change replaced, with that commit's copies, through the same path; it refuses a second rollback, which would re-apply the release the first one removed.
Rolling forward again is the next `bump`.

Three properties of `createCommitOnBranch` shape this, measured on 2026-10-16 on a throwaway gates branch as the builder App:

- A modified file keeps its mode, but an added file is always `100644`, and the mutation has no mode field. A caller that lacks a synced hook therefore cannot gain it through a bump, because `verify.sh` refuses a hook that is not executable; `bump` refuses that caller and names the file, and the remedy is one `sync.sh` push.
- The commit is verified (`signature.state` `VALID`, `wasSignedByGitHub` true), which the signature-requiring rulesets accept.
- A file under `.github/workflows/` is refused to the builder's default token (`Resource not accessible by integration`), so a bump cannot change the workflow that judges it.

The release's `sync.sh` runs on the machine that bumps, as `install.sh deploy` does, and the same proof gates both: it is on `main`, its `checks` run is green, and it was reviewed there.

Dependabot was the alternative for the lock and does not fit it: its `github-actions` updater reads only workflow files, so it cannot move `.github/gates.lock`, and it cannot run `sync.sh`, so even a bump of the workflow pin would arrive with drifted copies.
It stays the writer for the rare bootstrap pin bump, which needs `workflows` write.
