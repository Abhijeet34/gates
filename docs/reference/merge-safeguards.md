# Merge safeguards reference

The rows that refuse a change which relaxes a repository's own tests, workflows or rulesets, and the approval a recorded relaxation needs.

## The weakening guard

`run/weakening.py --base B --repo OWNER/NAME [--tests GLOB]...` compares a change's tests, workflows and branch rulesets with its merge base and refuses one that relaxes them, unless the relaxation matches a policy recorded in `policy/relaxations.toml`.
It reads that file from `$GATES_DIR`, the gates checkout at the locked commit, never from the tree under review, so a change cannot grant itself a policy and a locked caller moves its policies with its lock bump.
`--repo` defaults to `GITHUB_REPOSITORY`; with neither, or with no `GATES_DIR`, it exits 2.

| Kind | Finding | What a record matches |
| --- | --- | --- |
| `test-exemption` | a line added to a file `--tests` names that skips (a `.Skip(` through any receiver, not only `t`), ignores or marks a test todo, or a `continue` or bare `return`; a line moved within the file is not new | `ref`: the line holds exactly one regex or string literal, whose source with `\/` unescaped equals `ref`, and nothing that combines or negates it |
| `assertion-removed` | a file `--tests` names deleted, unless the same file is added at another path they name; or fewer assertion lines across those files than at the base, naming each file that lost some, so an assertion moved within or between test files is not a drop | `path`: the file's path fullmatches it |
| `context-removed` | a required status context gone from `.github/ruleset*.json` or `.github/rulesets/*.json`, or a ruleset that is not JSON | `context_to`: a pattern with `{from}` in it that one of the contexts the change added must fullmatch |
| `workflow-condition` | `paths-ignore`, `continue-on-error` other than `false`, or a job `if:` other than `always()` added to a job a required context names, or one such a job needs | `condition`: `<path>: <finding>`, such as `.github/workflows/ci.yml: job ledger: if: github.event_name == 'push'`, fullmatches it; the line number is left out |
| `moving-ref` | a `uses:` added at a ref that is neither a commit nor a `sha256:` digest; a ref already present at the base is not new | `ref`: the whole `uses:` value fullmatches it |

A moving ref that replaces a commit pin of the same workflow or action is refused whatever the records say.
The verdict prints each match, `weakening: moving-ref at .github/workflows/secret-scan.yml:6 matches recorded policy first-party-shared-at-main`, and that line is the record of the claim, so a change declares nothing.
An unmatched finding refuses and names itself; answering it is a gates pull request that adds a record, which covers every later change of the same shape.

A record names the kinds it covers, the repositories it applies to and one exact matcher per kind:

```toml
[[relaxation]]
id = "first-party-shared-at-main"
ratified = 2026-10-25
by = "maintainer decision"
kinds = ["moving-ref", "test-exemption"]
repos = ["Abhijeet34/*"]
ref = '^Abhijeet34/gates/\.github/workflows/shared-[a-z-]+\.yml@main$'
```

An assertion line is a call to `.Error`, `.Errorf`, `.Fatal`, `.Fatalf`, `.Fail` or `.FailNow` through any receiver, a word that starts `assert` (Node's `assert.equal`, Python's `assert` and `assertEqual`, Rust's `assert_eq!`, testify's `assert.Equal`), testify's `require.X(`, or `expect(`; a comment line is not one.
The count is net and by lines, so a dropped assertion with another added elsewhere in the named tests passes; the guard catches a test turned green by deletion, not one made weaker by rewording.
Moving or renaming a test file and editing it in the same change reads as a deletion; split the two or add a record.

The file is checked before anything is judged: an unknown table or key, a duplicate `id`, a `ratified` that is not a date, a kind outside the table above, a `repos` entry that is not `OWNER/NAME`, a matcher missing for a kind or present for none, or a pattern that does not compile exits 2.
Adding a record is a class-2 decision; `.github/owner-verify.toml` lists `policy/` and `run/` under `maintainer`, so the change needs the owner's approval at its head.

A caller runs it as a shadow row in its `.github/gates.toml`, naming its security tests:

```toml
[[gate]]
id = "weakening"
inputs = ["**"]
tools = { base = 'git merge-base "$BASE_SHA" HEAD' }
run = '''python3 "$GATES_DIR/run/weakening.py" --base "$BASE_SHA" --tests 'test/architecture/**' '''
shadow_since = 2026-10-26
```

`.ci/test-weakening.py` runs an inline job moved into a shared workflow at `@main`, with the test that requires a commit pin taught to skip exactly that ref, with and without the record, then a widened literal, a third-party ref, a repository outside the record's scope, a commit pin turned back into `@main`, a caller's own `policy/relaxations.toml`, each finding kind and each schema refusal.
It runs the security review's probes on a Go safeguard test, an assertion replaced by `_ = got`, `tt.Skip` inside a subtest, an early `return` and a deleted test file, each refused naming its kind, and an assertion moved within a file, moved to another file and a file renamed whole, each passing.
It runs factory's proved-tree ledger against the two `workflow-condition` records it was ratified under, held as a fixture since the factory was retired on 2026-12-06, and the same conditions on another job, in another workflow, widened, or in another repository, each refused; under this checkout's records the ledger is refused too.
`.ci/gate-registry.toml` proves the rows `weakening-test-exemption`, `weakening-context-removed`, `weakening-workflow-condition`, `weakening-assertion-removed` and `weakening-moving-ref`.

## The record-approval check

`run/record-approval.py --repo OWNER/NAME --pr N --head SHA` holds a change to `policy/relaxations.toml` to the maintainer's approving review, so a record is never added by the change that needs it.
It reads the pull request, its files and its reviews live through `gh api`, and exits 0 to pass, 1 to refuse and 2 when it cannot decide.

| The pull request | Verdict |
| --- | --- |
| does not change `policy/relaxations.toml`, or there is none (a push) | passes |
| changes it and was opened by `Abhijeet34` | refuses: GitHub refuses an author's approval of their own pull request, so a relaxation is opened by a bot identity |
| changes it, and `Abhijeet34`'s latest approving, changes-requested or dismissed review is `APPROVED` on the head commit | passes |
| changes it, and that review is on an older commit, is not `APPROVED`, or does not exist | refuses; a push after the approval needs a new one |
| lists fewer files than it changes, or the API cannot be read | cannot decide |

A commented review leaves the latest decision standing, as it does on GitHub.
A run for a commit that is no longer the head refuses, since the head's own run decides.

`ci.yml`'s `record-approval` job runs it on every pull request and on each review submitted or dismissed, and `checks` needs it, so a review re-decides the one required status.
The job runs the base commit's copy of the script, so a pull request cannot pass by editing it; only a base that predates the script runs the pull request's own.
`run/record-approval.py` is under `run/`, which `.github/owner-verify.toml` lists under `maintainer`.

`.ci/test-record-approval.py` serves each case through a stub `gh`: approved at the head, approved at an older commit, changes requested, no review, opened by the approver, the file left alone, another user's approval, a later change request, a dismissal, a comment after the approval, a second page of reviews, a rename away from the file, a truncated file list and a stale head.
`.ci/gate-registry.toml` proves the row `record-approval`.
