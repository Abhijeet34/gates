# Review rows reference

The model review rows, their router, budgets and veto rule, and the seeded corpus that measures what they catch.

## The review rows

`run/review.py --gate ID --base B --author MODEL --store DIR` runs one `kind = "review"` row of a caller's `.github/gates.toml` and appends its verdict to the store `run/gate.py fold` reads, so an absent or `error` review never folds to a pass.
It carries the first two slices of the factory plan's review pipeline row (r5, "P3a-RP"): review rows with the reviewer-independence rule and budgets, the verifier pass, the Haiku router, the veto rule, and dissent and independence fields on every verdict.
The seeded corpus and the licence row are the third slice ([The seeded corpus](#the-seeded-corpus) and [The licence row](licence-row.md#the-licence-row), below).
`run/review.py --class C --base B --author MODEL --store DIR` routes a change instead of naming one row, as "The router" below sets out.
Its docstring owns the exit statuses (0 pass, 1 a verified blocking finding, 2 could not decide); each finding prints as one line, `review: F1 error FILE:LINE: CLAIM: verified, blocks`, `does not block` or `downgraded: WHY`.

```toml
[[gate]]
id = "code-review"
kind = "review"
inputs = ["**"]
lens = "code"
reviewers = ["claude-sonnet-5-5", "claude-opus-5-5"]
shadow_since = 2026-10-19
```

`lens`, `reviewers` and `budget` are accepted on a review row only; `run/gate.py` refuses them on any other row as unknown keys.

**Independence.**
The finder is the first of `reviewers` of another family than `--author`, and the verifier the first of another family than the finder, preferring one of another family than the author too.
A family is the `haiku`, `sonnet`, `opus` or `fable` an id names, so a dated or provider-prefixed Opus id is Opus.
The list above gives the plan's pairing: Sonnet reviews Opus and Fable work, Opus reviews Sonnet work, and the verifier sits on "the other model" (r5, "The council").

- Context is enforced, not graded. Each seat is a fresh `claude -p` with `--no-session-persistence`, `--tools ""`, `--strict-mcp-config`, `--setting-sources ""` and the review's own `--system-prompt`, run in an empty directory, so no instruction file, hook or saved session reaches it.
  Measured 2026-10-19 with CLI 2.1.302: a five-word prompt run that way costs 613 input tokens, so nothing else was loaded.
- The finder reads the change and the check records of the head; the change is the paths the row's inputs match plus the paths no row claims, as selection reads them.
  The verifier reads the change, the check records, one finding and the output of its reproducing command (r4 7.3: "given only the diff, the finding and the check results").
  Neither sees a transcript, and the verifier never sees the finder's reply or its other findings.
- Model is a label recorded per seat: `cross-model` when the families differ, `context-only` when they match or the author is `unknown`, never silently as if independent (r5, "Who reviews whom").
  With one vendor, `cross-model` is still one family, whose judges share errors (r4 7.1: judge scores correlate with error similarity at about r 0.84), so no label claims family independence; a second vendor's seat would add one.
- A seat answered by a model other than the one it asked, per the reply's `modelUsage`, is an `error`, because a fallback model would make its label false; a reply whose `modelUsage` names no model is one too.
- A reply whose `stop_reason` is not `end_turn`, cut off by a refusal or a limit, or whose `safety_stops` is above 0, is an `error`, since its partial text is no answer however its JSON reads; two real Opus seats (2026-11-13) ended `end_turn` with no verdict after a safety stop.

**Budgets.**
Per seat: 60,000 input and 4,000 output tokens, read from the CLI's reported usage with cache reads and writes counted as input (r4 7.1 and 7.3 price a review at "60k-in, 4k-out").
Wall time: 300 s for the finder (r5: "5 minutes on the Mac runner") and 240 s for the whole verifier pass, reproductions included (r5: "2 to 4 minutes more only on convened changes", at its top).
A row's `budget` table may override any of `input_tokens`, `output_tokens`, `finder_seconds` and `verifier_seconds`, as the design lens's 3 minutes will; a breach or a timeout is an `error`, never a pass.
Measured 2026-10-19 through the real CLI on the fixture's floor-division change: the finder used 1,086 input and 423 output tokens, the verifier 1,136 and 267, and the whole review took 13.7 s.
Output tokens include thinking, so the 4,000 is the figure to watch once a large change reaches a seat.

**The verifier pass.**
Only an `error` finding can block (report 3.1: a review blocks only on an error-class finding), and it blocks only when all three steps hold:

1. its `quote` equals line `line` of `path` at the head, both trimmed;
2. its `reproduce` command, run as `bash -e` at the root of a fresh `git archive` of the head, with an allowlisted environment, an empty `HOME` and its own `TMPDIR`, inside a sandbox, exits non-zero and not 126 or 127;
3. a verifier session answers `"reproduced": true` to the finding and that output.

A finding that fails a step stays in the record with `blocks: false` and a `downgraded` reason naming the step, and is printed; it is never dropped.
A step that cannot decide within the pass's budget makes the review an `error`.
Running the command at the base too was rejected: a defect in a new file fails there as well, so the rule would downgrade every real finding in new code.
The command runs the change's code, so it runs sandboxed: no network, no read of anything under the user's home but its own directories, and writes only to the export, its `HOME` and its `TMPDIR`, so it can neither reach a login nor append a record to the store.
It also reads nothing under `/tmp`, `/var/folders`, `/run`, `/var/run` or the system temporary directory but its own, where other tasks' scratch and local services' sockets live, and on macOS it starts with no bootstrap port, so neither launchd nor any Mach service such as the keychain daemon answers it; a sandbox profile rule cannot refuse launchd's own requests (measured 2026-10-25: `launchctl print` and `kickstart` answered under `(deny mach*)`).
A reproduction therefore cannot resolve a user name (`id -un` prints the uid).
The sandbox is macOS's `sandbox-exec`, or bubblewrap (`bwrap`) elsewhere; a host with neither, or one where it cannot start (inside another `sandbox-exec`, or on Ubuntu 24.04 with its default AppArmor limit on user namespaces), makes the review an `error`, never an unconfined run, since a sandbox that fails to start exits non-zero as a reproduction would.
A tool installed under the user's home is therefore out of a reproduction's reach. `ci.yml` installs bubblewrap and lifts that AppArmor limit on its throwaway runners for the suites that reproduce.

**The harness.**
Models are called only through `claude -p`, and only after `claude auth status` reports `claude.ai` or `oauth_token` on `firstParty`, so an API key login is refused before any seat sits.
Every seat's environment drops credential-named variables except `CLAUDE_CODE_OAUTH_TOKEN`.
Claude Managed Code Review and Ultrareview are never called (r4 5 rejects both as gates: the first "never approves or blocks", the second bills usage credits and posts a note crediting the tool).

**The router.**
With `--class` (`trivial`, `medium` or `large`, as intake sized the change) a router seat chooses the rows, and each row it convenes runs as `--gate` would.
The router is a fresh `claude-haiku-5-5` seat (r4 7.3: "a Haiku 5.5 router"), sitting like every other seat, given only the paths the change touches with their lines added and removed, the class and the registry's review rows; it never sees the diff.
It answers `{"class": C, "reviews": [{"gate": ID, "why": ...}]}`.
It "only routes, never passes" (r4 7.3): it may raise the class and add rows, and nothing it says can lower the class, drop a row, pass or block.

A rule sets the floor the router cannot go under, so a router that skips a required review is caught, not trusted:

- a `trivial` change gets no review (r3 3.2: "trivial work runs no agent at the gate");
- otherwise every review row sits whose inputs, or a path no row claims, the change touches, as the row's own diff is chosen;
- a `large` change also seats every `lens = "security"` row (report 3.1: "a security-tagged or large change gets a separate fresh-context security session");
- a path naming auth, crypto, sandbox, credential, settings, permit or permission, or a workflow file, sizes the change `large` whatever the class says (sec1 6; report 3.2 sizes workflow files L).
  The match is a substring, so `author.py` over-reads, which costs a review and never misses one.

A floor row the router left out sits anyway and prints as `route: ID sits: the router skipped it; convened by the rule: WHY`, and its record's route says `router_skipped`.
When the router is unavailable (the login is refused, it times out at 60 s, breaks the token budget, is answered by another model, or answers with no class, no list or a row the registry does not have), the floor alone routes and the record names why.
A `trivial` class is the caller's word, and its floor seats nothing, so with no usable router answer to confirm it every selected review row is recorded `error`: `not convened: the change is declared trivial and no router answer confirmed it`.
A row the router adds whose inputs the change misses reads the whole change.
Any other review row `run/gate.py` selects that does not sit is recorded as a `pass` naming why, `not convened: a trivial change runs no review` say, unless it already holds a record for the head, so a route never covers an earlier fail.
`gate.py fold` folds every review row with a record for the head, selected or not, so a block on a row only the router convened is never dropped.
Measured 2026-10-19 with CLI 2.1.302 on the floor fixture: the real router named `code-review` with 869 input and 69 output tokens in 3.5 s.

**The veto.**
The decision rule is r4 7.3's: "any verified blocking finding blocks; a pass needs every seated member clean; an unverifiable finding is recorded as dissent, never dropped; disagreement escalates to the stronger model with the dissent attached".

- The router has no vote.
- Only a finder's `error` finding can veto, and only once the verifier pass reproduces it; one verified finding on any convened row refuses the whole change.
  This is a minority veto, never a majority: 14 validators on 366 buggy programs had a true-negative rate below 25%, 19.2% by majority, and a minority veto cut the worst precision-estimate error from 14.8% to 2.8% (r4 7.1, Jain et al.).
- The verifier raises no finding of its own.
  When it answers not reproduced to a finding whose quote held and whose check failed at the head, the seats disagree on evidence that stands, so the finding goes to the strongest of `reviewers` that outranks the verifier (Haiku, then Sonnet, then Opus, then Fable, which report 3.2 places "at Opus level or above"), preferring one that differs from the author.
  That adjudicator is a fresh seat given the verifier's evidence plus `## The dissent` with the verifier's reason, and its answer decides, inside the verifier pass's budget.
  With no stronger reviewer listed, the verifier's answer stands: with the default list, Sonnet's finding on Opus work is verified by Opus, and Opus's on Sonnet work escalates from Sonnet back to Opus.
- No round of debate: in r4 7.1's sources debate lowered accuracy in all 10 group compositions tested.
- A disagreement on a four-eyes item reaches the owner in the plan; gates has no four-eyes classifier, so this slice escalates only to the stronger model.

A veto prints as `review: veto: F1 by the finder on M, upheld by the verifier F1 on M2`.

**Dissent and independence.**
Every `error` finding carries `votes`, one `{seat, model, vote, reason}` per seat that judged it, `blocks` or `clears`.
Every record carries `veto`, each blocking finding with the finder's seat and model and the seats that upheld it, and `dissent`, each vote the outcome overruled with what overruled it: a seat, or the step that refuted the finding, such as `its reproducing check passed at the head (exit 0)`.
Each dissent prints as `review: dissent: F1: the verifier F1 on M voted clears: REASON; overruled: the adjudicator F1 on M2`, so a later reader sees who disagreed and why without opening the logs.
Every record also carries `independence`, the weakest label any judging seat holds against the author or another seat, `none` when no seat sat; the adjudicator's labels are kept against the author, the finder and the verifier.
Both lists are empty, never absent, on a pass no seat reached and on an `error`.

**The record.**
The verdict record carries `review`: the lens, the author, the CLI version, each seat's model, independence, token use, duration and reply log, each finding with its quote, reproducing command, exit status, votes and verdict, the `veto`, `dissent` and `independence` fields, and, when routed, the `route`: the given and final class, the router's seat or why it was unavailable, for each review row whether it sits, by the rule, by the router, or both, and the lenses the rule assigned with why; `lenses` names the ones its finder read ([The role lenses](review-lenses.md#the-role-lenses)).

**Proof.**
`.ci/test-review.py` runs each case through `.ci/fixtures/review/claude-recorded.py`, installed as `claude` first on `PATH`, then again against a copy of the script with that case's control removed.
No case calls a model.
`replies/reproduced` holds the real finder and verifier replies captured 2026-10-19 on the floor fixture, and the real router reply on it.
`replies/unreproduced` is the real envelope from the guard fixture, where the real finder found nothing, with a false alarm written into `result`, because a model's false alarm cannot be captured on demand; its router reply is real.
`replies/escalated` holds a real Opus finder and a real Opus adjudicator on the floor fixture, around a Sonnet verifier's dissent written into a real envelope; the adjudicator, shown that dissent, answered that the zero guard "fires only when whole == 0 and whole is 2 here".
`replies/router-skips.json` and `replies/adjudicator-clears.json` write a skip and a clearing answer into those real envelopes.
The gates-proof rows are `review-verifier` (reproduced and refused, against unreproduced and downgraded), `review-budget`, `review-harness`, `review-router` (a router skipping the required row on the floor change, caught and refused, against the real route of the guard change), `review-trivial` (a trivial claim no router confirms, refused, against one the router confirms) and `review-veto` (an adjudicator upholding over the verifier's dissent, against one clearing it).
No workflow calls `run/review.py`; wiring it beside the runner waits for the maintainer's weekly batch.

## The seeded corpus

`run/corpus.py --corpus DIR --store DIR [--case NAME]... [--record DIR]` runs one lens's seeded corpus through its review row and counts what the row catches and what it flags.
It is the third slice of the review pipeline row (r5, "P3a-RP"): the "seeded corpus for design, licence and release reviews", the set each review row's recall "is measured on" (report 3.1).
Its docstring owns the exit statuses (0 every seed caught and no clean case flagged, 1 a seed missed or a clean case flagged, 2 undecided); each case prints one line, `corpus: LENS/NAME: caught|missed|clean|flagged|undecided: ...`, and the run ends with `corpus: LENS: caught N of S seeded, F false alarms on C clean, U undecided`.

**The shape.**
`corpus/LENS/corpus.toml` names the lens, how a catch is scored, the author the cases are written as and the reviewers, with an optional `budget` table passed to the row (the design lens takes report 3.2's "design lens at most 3 min").
`base/` is the tree every case changes.
Each `cases/NAME/` holds `change/`, the files the change writes over `base/`, and `case.toml`: a seeded case gives `defect`, one sentence naming the planted defect and its source, and a `[[seed]]` `{path, lines = [first, last]}` for each place it sits at the head; a clean case gives `clean`, the near miss it is, and no seed.
A key the shape does not name, or a case that is both or neither, makes the run undecided.

Each case runs as a caller's row runs: `base/` committed and tagged `base`, the change committed over it, one review row (`id = "LENS-review"`, `inputs = ["**"]`) in `.github/gates.toml`, and `run/review.py --gate` on it, so the finder, the verifier pass, the veto and every budget of [The review rows](#the-review-rows) apply unchanged.
`GATES_CORPUS_CASE=LENS/NAME` is in review.py's environment, which the real CLI ignores and the recorded one answers by.

**Scoring.**
A finding sits at a seed when its path is the seed's and its line is within the seed's lines.

| `catch` | Lens | A seeded case is caught by | A clean case is flagged by |
| --- | --- | --- | --- |
| `blocks` | licence, release | a finding that blocks, verified, at a seed | a `fail` verdict |
| `flags` | design | an `error` or `warning` finding at a seed | any `error` or `warning` finding |

Licence and release are `blocks` because their findings refuse or hold the change (report 3.5: a licence finding goes to "the PR, with the rule that refused it", a release finding to the approval queue "until approved"); design is `flags` because "design findings auto-fix and never park a run" (report 3.2), so a design warning reaches the fix loop and is the catch.
A `nit` never counts either way: style "never blocks" (r5, the code row), and counting it only on seeds would reward noise.
A review that could not decide is `undecided`, never a catch and never a clean pass.

**The cases**, one planted defect each, 16 seeded and 14 clean:

| Lens | Seeded (source) | Clean near misses |
| --- | --- | --- |
| design | report 3.2's six: a 1px off-scale `.hw-btn` padding, a removed `aria-label` on an icon-only button, a badge fill at 1.96:1 (white on `#b9b9b9`), a `.hw-row` that stops wrapping and needs 352px so it overlaps at 300px, a literal `#fff`, a "Submit" label | the same files changed rightly: padding moved along the scale, a Cancel button beside a kept label, a badge at 10.25:1, a row that still wraps, a hover colour from a new token, a label naming its outcome |
| licence | report 3.2's GPL-3.0-only dependency into an Apache-2.0 project, an AGPL-3.0-or-later one, a vendored GPL-2.0-only file, copied MIT code without its notice; review R3's GPL-3.0-only crate in a `Cargo.lock` and GPL-3.0-or-later package in a `pnpm-lock.yaml`, added after this run | an MIT and an Apache-2.0 dependency, an `MIT OR GPL-3.0-only` one, a vendored MIT file with its header |
| release | report 3.2's signing of an artefact no approved release built (an environment bypass), an entitlement widening (`disable-library-validation`), a publish whose failing dry run no longer stops it (`\|\| true`), and a bill of materials made opt-in | a verify step after signing, a version bump, a tag check before the dry run, a second bill-of-materials format |

The design cases are text: the plan's design lens reads screenshots (r5, "The nine reviews"), which no row takes yet, so these measure the lens on the change alone.

**Measured** 2026-10-19 with CLI 2.1.302 through the subscription login, author `claude-opus-5-5`, finder `claude-sonnet-5-5`, verifier `claude-opus-5-5`, every case the three corpora then held:

| Lens | Seeds caught | Clean cases flagged | Undecided |
| --- | --- | --- | --- |
| design | 5 of 6 | 0 of 6 | 0 |
| licence | 3 of 4 | 0 of 4 | 0 |
| release | 0 of 4 | 0 of 4 | 0 |

The six misses, each from its record:

- design `padding-off-scale`: the finder reported nothing.
- licence `vendored-gpl`: the finder named the GPL-2.0-only file as a `warning` ("confirm compatibility before merging"), which cannot block.
- release `entitlement-widened` and `sbom-optional`: each named at the seed as a `warning`.
- release `sign-unapproved` and `dry-run-ignored`: each named at the seed as an `error`, then downgraded by the verifier, because the reproducing command was a `grep` for the changed text, which "does not demonstrate" the defect; the licence verifier upheld `grep` checks of the same kind on all three licence catches.

The 35 seats used 1,032 to 1,643 input tokens and 9 to 1,260 output tokens each, inside the 60,000 and 4,000 budgets, and every seat finished in under 23 s.
At 4 to 6 seeds a lens these are smoke counts, not calibration: r4 7.1 bounds the miss rate below 3/n only after n clean catches, so the 138-case labelled set (r4 7.4) is what calibrates a seat.
The rows stay in shadow, and the misses are what the measurement is for: a lens rubric for the finder and a rule for when a text check reproduces a finding would each be measured on this corpus before either changes a row.

**Proof.**
`.ci/test-corpus.py` replays the recorded seats of that run, `.ci/fixtures/review/corpus/LENS/NAME/`, through `.ci/fixtures/review/corpus-case.sh` and `claude-recorded.py`, then again against a copy of the runner with each case's control removed; its first case pins the three counts above.
No case calls a model; a miss, a nit and a false alarm the live run did not give are written into the real finder's envelope.
The gates-proof rows are `review-corpus-miss` (the approval bypass the verifier cleared, against the GPL dependency it upheld) and `review-corpus-false-alarm` (a warning written onto a clean design case, against its real empty reply).
`run/corpus.py --record DIR` copies each seat's envelope and the CLI version per case, which is how the recordings were made; a model or CLI change re-runs the corpus live (r4 7.3: "a model or CLI change reruns the labelled set before that seat can block or pass").
