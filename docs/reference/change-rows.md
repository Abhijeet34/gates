# Change rows reference

The contract, migration and fact rows a caller declares in `.github/changes.toml`.

## The change rows

`run/change-gates.py contracts|migrations|facts [--base B] [root]` judges one change against what a repository declares in `.github/changes.toml`.
Its docstring owns the exit statuses (0 nothing to name, 1 a finding, 2 could not decide, with a typed `refused (TYPE)` line) and the declaration keys.
Nothing is guessed from the tree: a repository that declares nothing gets `refused (undeclared)`, so a row cannot pass over a file it was never told about.
With a `--base`, `contracts` and `migrations` read the declarations as the base commit has them, so a change is judged by the declarations it was written against.
A base with no `.github/changes.toml` is `undeclared`, which means the change that first adds the file is refused once; a base of forty zeros has no commit to read and uses the working tree's.
`facts` reads the working tree's declaration, because the declaration is where a change records its decision, and compares it with the base's.
A snapshot, a migration directory or a migration that is, or sits behind, a symlink leaving the tree is `refused (outside-tree)`, and a declared command runs with `PATH`, the locale, `TMPDIR` and an empty `HOME`, not the runner's credentials.

**What the callers declare today** (read 2026-10-19 across the fleet's clones):

| Row | Found | So the row takes |
| --- | --- | --- |
| contract snapshots | `skills/<name>/SKILL.md` in `chrome-devtools-axi`, `gh-axi`, `quota-axi`, `tasks-axi` (all four retired 2026-12-13) and `pointback`, each named as the CLI contract. Four are generated from the CLI's help text and drift-checked in the caller's own tests (`build:skill -- --check`, `test/skill.test.ts`); `pointback`'s is hand-written and its `AGENTS.md` says to change it "with any command, flag or field it names". No JSON schema file and no exported API snapshot exists. | a `snapshot` and either `sources` (the hand-written case) or a `command` that prints it (the generated case) |
| migrations | one directory of files: `halderworks-site` `migrations/NNNN_name.sql`, applied by `wrangler d1 migrations apply`. `quoth`'s `migrate.rs` moves folders between bundle identifiers and `quoth`'s and `papertrace`'s SQLite schemas are code, so they have no files to protect. | a `dir`, a `pattern` and an optional `dry_run` |
| facts | no repository declares one. | a `fact` with its superseded statements |

```toml
[[contract]]
id = "pointback-cli"
snapshot = "skills/pointback/SKILL.md"
sources = ["bin/**", "src/cli.js"]        # or a command that prints the contract

[[migrations]]
id = "d1"
dir = "migrations"
dry_run = "sqlite"                         # or a shell command; SCRATCH and NEW_MIGRATIONS are set

[[fact]]
id = "zizmor-pin"
now = "1.30.0"
was = ["1.29.0"]                           # each is swept once, in the change that adds it
decision = "maintainer decision 2026-10-19, README.md"
allow = ["CHANGELOG.md"]                   # files that may quote the old statement as history
```

**Contracts.**
With `sources`, a change to one of them is refused unless the same change touches the snapshot, so the check needs no build and no tool.
Its limit is that a source edit that leaves the contract alone still has to touch the snapshot: on `pointback`'s history 13 of the 21 commits that touched `bin/pointback.js` or `src/cli.js` did not touch `SKILL.md` (nine are `fix(...)`, one `chore`, three `feat`), so coarse `sources` raise many alarms and a caller should list the files that define commands and flags.
That is a reason for the shadow window, and for `command` where the contract can be printed: the output must equal the snapshot byte for byte, whatever changed, with no false alarm of that kind.
The four generated skills already run that comparison themselves, so no row is proposed for them.

**Migrations.**
A migration file that is edited or deleted on the change is refused when it is on the base (`git diff B...HEAD`, a rename counting as a delete and an add), because its database has applied it and a fix is a new migration.
Ordering a new file after the last landed one is a further rule this does not make.
The dry run applies the directory's files in name order to a scratch database, so a new file that breaks against the landed schema is named with SQLite's message.
`sqlite` is built in because D1 is SQLite, which also lets the row run with no tool installed; a shell command covers any other engine; `wrangler d1 migrations apply DB --local --persist-to "$SCRATCH"` would be the D1 form, and was not run here.
A migration is repository code, so the built-in dry run denies `ATTACH`, which would let one write a file elsewhere on the machine.
Measured on a clone of `halderworks-site` with the row declared: a valid `0002` passes, one that indexes a missing column is named ("no such column: nope"), and an edit of `0001_waitlist.sql` is named.

**Facts.**
A fact is declared by the change that supersedes it: the old statement moves into `was`, the new truth into `now`, and `decision` says where the decision is recorded.
A statement is a literal string on one line of a tracked text file, at word boundaries (`1.28.0` does not match `1.28.01` or `11.28.0`); a file listed in `allow` and the declaration file are not swept, and a binary file or one over 1 MB is not read.
Only a `was` entry that this change added is swept (the base's declaration is the comparison), so a decision made last month does not re-fire, and without `--base` every entry is.
Literals, not paraphrases, because a sweep that cannot be reproduced cannot be a gate: it will not find a sentence that says the same thing in other words, and it keeps `was` as short as is unambiguous.
Measured over this repository when it tracked 88 files, with `was = ["1.29.0"]`: 17 lines across 5 files in 0.07 s.

**The rows**, in a caller's `.github/gates.toml`, in shadow until the promotion rule in `run/gate.py` lets them block, and `scoped = true` so a change to a path they do not name does not select them (`inputs` is the caller's list of its own paths):

```toml
[[gate]]
id = "contracts"
inputs = ["bin/**", "src/cli.js", "skills/pointback/SKILL.md", ".github/changes.toml"]
scoped = true
tools = { base = 'git merge-base "$BASE_SHA" HEAD' }
run = 'python3 "$GATES_DIR/run/change-gates.py" contracts --base "$BASE_SHA"'
shadow_since = 2026-10-19

[[gate]]
id = "migrations"
inputs = ["migrations/**", ".github/changes.toml"]
scoped = true
tools = { base = 'git merge-base "$BASE_SHA" HEAD' }
run = 'python3 "$GATES_DIR/run/change-gates.py" migrations --base "$BASE_SHA"'
shadow_since = 2026-10-19

[[gate]]
id = "facts"
inputs = [".github/changes.toml"]
scoped = true
tools = { base = 'git merge-base "$BASE_SHA" HEAD' }
run = 'python3 "$GATES_DIR/run/change-gates.py" facts --base "$BASE_SHA"'
shadow_since = 2026-10-19
```

The `facts` row runs when the declaration changes, which is when a decision is recorded; a new file that states an old fact later is not caught by it.
`.ci/test-change-gates.py` runs these three rows through `run/gate.py`, folds each red one to `shadow`, and shows a change to `src/app.py` leaves them unselected.
Seven registry rows (`contract-snapshot-sources`, `contract-snapshot-command`, `migration-immutable`, `migration-dry-run`, `fact-change-sweep`, `migration-declared-at-base`, `contract-snapshot-contained`) prove the script by execution.
No workflow calls it: `BASE_SHA` and a `.github/changes.toml` come from a caller, and a step is the maintainer's weekly batch.
