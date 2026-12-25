# Documentation rows reference

The five document rules of `run/docs-truth.py` and the templates its `shape` rule reads.

## The documentation rows

`run/docs-truth.py owner|commands|budget|emdash|shape [root]` answers five rules from the tree alone; its docstring owns the exact scope.
Path truth (`run/instruction-truth/path-truth.py`) and the instruction size caps (`run/instruction-truth/size-limit.py`) already exist and are not repeated: this script judges what they skip.

- **`owner`**: every `AGENTS.md` and `CLAUDE.md` is listed in `.github/docs.toml` with a non-empty `owner` and a `reader` of `agents`, `compliance` or `clients` (report 7.3's three readers). Any other Markdown file is judged only when it is listed.
- **`commands`**: a command in a shell-tagged fence of any Markdown file must parse under `bash -n` and its command word must exist. Path truth skips fenced blocks, which is where a renamed script goes stale unnoticed.
  "Exists" means a bash builtin or keyword, a file of the tree (executable when run directly, present when handed to `bash`, `sh` or `python3`), or a program the manifest lists under `tools`.
  A `PATH` lookup was rejected because it would judge the machine running the check, so a runner without `gitleaks` would refuse every caller's docs; running `--help` was rejected because it executes what the document says.
  A command word holding `$`, a glob or `~`, a heredoc body and inline backtick spans are not judged: a span such as `git push` is as often a noun as an instruction.
- **`budget`**: the root `AGENTS.md` is at most 8,000 bytes. The plan asks for a word budget, but the fleet's instruction budgets are all bytes or lines: a home file of at most 5,250 bytes (5,000 in factory plan r5, "Budgets", raised by the owner on 2026-12-09 to hold two standing rules; enforced by `size-limit.py`), a repository file under 8,000 bytes (the same section and report 7.2, "a root `AGENTS.md` of at most 8,000 bytes") and 200 lines (report 7.2, one caller's target; `size-limit.py`).
  No word figure exists to take, and converting bytes to words would invent one, so the 8,000 is the only new number and it keeps its unit. A nested `AGENTS.md` has no fleet budget and is not judged.

- **`emdash`**: no Markdown file carries an em dash, except a forked file.
  The rule is "Never use the em dash" in the maintainer's global agent instructions and in the draft skill's hard rule 1.
  The exemption is recorded in factory plan r5, "Docs and writing, no AI slop" ("em dashes (forked files exempt)").
  A fork is a file with the `<!-- LOCAL FORK` header that the fork policy (FORKS.md, "What is forked") puts at the top of a forked `SKILL.md`, found in its first 30 lines so that a quotation of the header lower down exempts nothing.
  The exemption is for the dash only: this rule judges nothing else.
  Measured on this tree, 2026-10-19: 0 findings.

Read tracking is left out. Report 7.3 counts reads from the event log (`record.read`) and retires a document unread for a quarter, and a gate cannot decide that deterministically:

- The log is not in the tree, so it cannot enter the runner's cache key, and the same commit would fold differently from one day to the next.
- A quarter without a read is a clock, not a property of the commit under review.
- A session loads an instruction file whole, so every `AGENTS.md` counts as read on every run and the measure says nothing about it.

It fits a scheduled report over the log, as the budget monitor does for step times, which is the maintainer's to add.

Each rule is a row of a caller's `.github/gates.toml`, in shadow until the promotion rule in `run/gate.py` lets it block. They are `kind = "check"` because a `docs` row has no `run` and takes a recorded review verdict.
The commands row lists `**` as inputs because a script that is deleted or loses its executable bit changes the verdict without touching a document:

```toml
[[gate]]
id = "docs-owner-reader"
inputs = ["**/*.md", ".github/docs.toml"]
run = 'python3 "$GATES_DIR/run/docs-truth.py" owner .'
shadow_since = 2026-10-19

[[gate]]
id = "docs-commands-run"
inputs = ["**"]
run = 'python3 "$GATES_DIR/run/docs-truth.py" commands .'
shadow_since = 2026-10-19

[[gate]]
id = "docs-agents-budget"
inputs = ["AGENTS.md"]
run = 'python3 "$GATES_DIR/run/docs-truth.py" budget .'
shadow_since = 2026-10-19

[[gate]]
id = "docs-no-em-dash"
inputs = ["**/*.md"]
run = 'python3 "$GATES_DIR/run/docs-truth.py" emdash .'
shadow_since = 2026-10-19

[[gate]]
id = "docs-shape"
inputs = ["**/*.md", ".github/docs.toml", ".github/changes.toml"]
run = 'python3 "$GATES_DIR/run/docs-truth.py" shape .'
shadow_since = 2026-11-12
```

`.ci/test-docs-truth.py` runs the cases of all five rules and runs these rows through `run/gate.py`, which folds each to `shadow` with a `shadow_since` and refuses without one. No workflow calls the script: a step in `shared-instruction-truth.yml` is the maintainer's to add in the weekly batch.
`.ci/check.sh` runs `owner`, `commands`, `budget`, `emdash` and `shape` on this tree.

### The `shape` rule and the templates

`shape` holds every document below the root files to the template of its kind.
The templates are `policy/docs/<kind>.<n>.md`, one per kind, read from the gates tree the script runs from, never from the caller.
Each is a heading skeleton: its `##` headings are required in order, other sections may sit between them, and a document's heading may extend the template's after a colon (`## Steps: on macOS`), the rule `repo-standard` applies to READMEs.
A heading marked `<!-- optional -->` is not required, and a heading holding a placeholder fixes only the text before it, so a tutorial's `## 1. <!-- fill: ... -->` asks for some heading starting `1.`.

| Kind | Template | Place that gives the kind |
| --- | --- | --- |
| `tutorial` | `tutorial.1.md` | `docs/getting-started.md` |
| `howto` | `howto.1.md` | `docs/how-to/` |
| `reference` | `reference.1.md` (no required headings) | `docs/reference/` |
| `explanation` | `explanation.1.md` | `docs/explanation/` |
| `architecture` | `architecture.1.md` | `docs/architecture.md` |
| `decision` | `decision.1.md` | `docs/decisions/` |
| `spec` | `spec.1.md` | `docs/spec/` |
| `runbook` | `runbook.1.md` | `docs/operations.md` |
| `postmortem` | `postmortem.1.md` | `docs/postmortems/` |

`readme` and `agents` are accepted as kinds and judged by `repo-standard check`, not here, and `docs/README.md` is the index and has no kind.
A document anywhere else takes its kind from a row of `.github/docs.toml`, whose `path` may be a glob; such a row needs no `owner` or `reader`, and `owner` skips it:

```toml
surfaces = ["cli", "site"]

[[doc]]
path = "docs/*.md"
kind = "explanation"

[[doc]]
path = "docs/operations.md"
template = 2
```

`shape` refuses, each with a line naming the file:

1. a manifest key, surface or kind it does not know, a `path` that matches nothing, a document two rows classify, or a `template` number with no file;
2. a `.md` under `docs/` with no kind (`unclassified`);
3. a document missing a required heading of its template version, naming the heading, or carrying them out of order;
4. a placeholder (`[[FILL:` or `<!-- fill:`) left in prose, outside a fence or code span;
5. a document the `surfaces` require that does not exist;
6. a `reference` document that no `[[contract]]` of `.github/changes.toml` names as its `snapshot`, so the `contracts` row of `run/change-gates.py` keeps it true.

The surfaces are `cli`, `plugin`, `library`, `service`, `site` and `app`, and each requires these documents; a document required only once something happens (a second process, a first incident) is the reviewer's to ask for, because no tree shows the trigger:

| Surface | Required |
| --- | --- |
| `cli`, `plugin`, `library` | a reference |
| `service` | a reference, the architecture, `docs/explanation/threat-model.md`, the runbook |
| `site` | the runbook |
| `app` | a reference, the tutorial, a how-to, the architecture, the threat model, the runbook, a spec |

A template never changes its required headings in place, because a lock bump would then turn every caller red at once.
A changed shape is a new file, `runbook.2.md` beside `runbook.1.md`, and a document is held to the version its row names (absent means 1), so after the bump `shape` prints `outdated: docs/operations.md follows runbook 1, newest is 2` and exits 0.
A docs task per repository reshapes the document and sets `template = 2`; once no caller prints the line, `runbook.1.md` is deleted and a document still on 1 is refused under rule 1.
A wording-only change, such as guidance text or an optional heading, edits the file in place.

`.ci/test-docs-truth.py` holds a red case for each refusal and a green tree, runs `outdated` against a copy of the script beside a two-version template set, requires a verbatim copy of each template to be refused for its placeholders and an answered copy to pass, and runs `mdcheck.py --strict` over the templates where the `md` skill is installed (it is not on a CI runner, and the suite says it skipped).
`.ci/gate-registry.toml` proves the row `docs-shape`.
