# Pull request rows reference

The scan of a pull request's title and body, and the convention its title, body and head branch follow.

## The text rows

`run/pr-text.py` scans a pull request's title and body: `gh pr view N --json title,body | python3 run/pr-text.py`. Its docstring owns the rules and the exit statuses (0 clean, 1 a finding, 2 could not decide).
Each finding is one line, `pr-text: body:3: em-dash: "..."`, with the line of the title or body.

| Rule | What it refuses | Where the rule is written |
| --- | --- | --- |
| `em-dash` | U+2014 | "Never use the em dash" in the maintainer's global agent instructions; the draft skill's hard rule 1; VOICE.md, "What to avoid" |
| `slop-phrase` | 14 phrase patterns, among them "delve", "seamless", "game-changing", "at the end of the day", "in conclusion", "best-in-class" | the draft skill's hard rule 4; VOICE.md, "What to avoid" |
| `attribution` | a `Generated with` or `Co-authored-by` line naming an agent | the commit-msg hook in `system-maintenance/git-hooks`, whose vendor list it copies; a pull request body can become the squash commit's message |
| `home-path` | `/Users/<name>` or `/home/<name>`, except `runner`, `Shared` and the placeholders `user`, `username`, `name`, `you`, `me` and `example` | the exposure gate, which refuses this machine's own home path on a push but reads no pull request text |
| `security-marker` | a count of alerts, advisories, vulnerabilities, findings or CVEs with a security source (the shape `exposure-scan.py` refuses), a Dependabot, code-scanning or secret-scanning alert by number, a GHSA id, a CVE id | `exposure-scan.py`, `content.vulnerability-count`; the pull request line stays neutral about what a finding was |

The factory plan counts 14 slop classes ("Docs and writing, no AI slop") and none of the records read for this change lists them, so the slop rule is the phrases the two written voice rules name, and not a list invented here.
The plan's own bar for a deterministic rule excludes soft phrases, so "leverage" as a verb, "robust" as filler and empty intensifiers are left to review: `.ci/test-pr-text.py` pins a body that uses the first two as clean.
Hidden characters are left out because `watermark-scan.py` already owns them for files, and a pull request body is the one place it does not read; adding that is a separate row.

The text is not in the tree, so the runner's cache key would reuse a pass after the body changed.
The row names the text as a tool probe, whose output enters the key, and `.ci/test-pr-text.py` shows a pass followed by a fresh fail on one tree when only the text changed:

```toml
[[gate]]
id = "pr-text"
inputs = ["**"]
tools = { pull-request = 'gh pr view "$PR_NUMBER" --json title,body' }
run = 'gh pr view "$PR_NUMBER" --json title,body | python3 "$GATES_DIR/run/pr-text.py"'
shadow_since = 2026-10-19
```

Five registry rows (`pr-text-slop`, `pr-text-em-dash`, `pr-text-attribution`, `pr-text-home-path`, `pr-text-security-marker`) prove the script by execution, one per rule class, under the surface "Pull request text".
No workflow runs the script on its own, since `run/pr-conventions.py` runs it from the event payload ([The convention rows](#the-convention-rows)): fetching the text needs a step with `pull-requests: read`, which is the maintainer's weekly batch.

## The convention rows

`run/pr-conventions.py EVENT.json` judges a pull request's title, body and head branch, read from the `pull_request` event the runner holds at `$GITHUB_EVENT_PATH`.
It reads nothing else and fetches nothing, so it needs no token scope beyond the `contents: read` the shadow job already has.
Its docstring owns the rules and the exit statuses (0 clean or not a pull request, 1 a finding, 2 could not decide).

| Part | Rule | Where the rule is written |
| --- | --- | --- |
| title | `<type>(<scope>)!: <subject>`, type one of `fix`, `feat`, `docs`, `chore`, `deps`, `ci`, `test`, `perf`, `refactor`, at most 72 characters, no trailing period | `~/STANDARDS.md`, "Commits"; a squash merge makes the title the commit subject |
| body | every required section of `.github/PULL_REQUEST_TEMPLATE.md` once, in order, filled, a fenced block where the template has one, no template comment or `{{field}}` left in the prose; then `run/pr-text.py` on title and body | `repo-standard body pr` |
| branch | `<type>/<lowercase-slug>`, type one of the commit types plus `build`, `revert` and `security` | `repo-standard branches` |

The template is this checkout's own, at the locked gates commit, not the pull request's, so a change cannot loosen the check by editing its template.
The body rules are a copy of `repo-standard`'s, which no caller's runner can read; on 2026-12-08 both decided the same for all 20 open pull requests the body rules apply to.

**Bots** are known by login and numeric id together, so a look-alike account or a borrowed branch name exempts nothing, and each is still held to what it controls:

| Author | Head | Checked | Not checked |
| --- | --- | --- | --- |
| `dependabot[bot]`, 49699333 | any | the title's type, which `dependabot.yml`'s `commit-message` sets; the head under `dependabot/` | the body, generated release notes; the title's length |
| `github-actions[bot]`, 41898282 | `release-please--` | the title's type | the body and the title's length, both release-please's |
| `run/bump-identity` | `gates-lock/` | the title, the head `gates-lock/<12 hex>`, `run/pr-text.py` on the body | the template sections, since `bin/gates.py` writes the body |

release-please opens its pull request with the workflow token, so its author is `github-actions[bot]`, and the head narrows that identity to release-please.
`bin/gates.py` opens bump pull requests as the builder App, the same identity as every agent pull request, so the `gates-lock/` head is what tells a bump from an agent's change.

**The row** runs in shadow in this repository's `.github/gates.toml`:

```toml
[[gate]]
id = "pr-conventions"
inputs = ["**"]
tools = { pull-request = 'git hash-object "$GITHUB_EVENT_PATH"' }
run = 'python3 "$GATES_DIR/run/pr-conventions.py" "$GITHUB_EVENT_PATH"'
shadow_since = 2026-12-08
```

The event is not in the tree, so its digest is a tool probe and enters the key; `.ci/test-pr-conventions.py` shows a pass followed by a fresh fail on one tree when only the event changed, folded as `shadow`.
Outside a workflow the variable is unset, the probe fails and the runner records an `error`, never a pass.
`gate-shadow.yml` runs on `opened`, `synchronize` and `reopened`, so an edit of the title or body alone is judged at the next push; promotion needs a caller that also runs on `edited`.
Four registry rows (`pr-conventions-title`, `pr-conventions-body`, `pr-conventions-branch`, `pr-conventions-dependabot`) prove the script by execution.

**Against the open pull requests** on 2026-12-08, 49 readable across 14 repositories, the row would report 6 red:

- three Dependabot titles typed `build`, which the type list does not hold, so their `dependabot.yml` prefix is the fix;
- one agent title of 73 characters;
- two pull requests on `claude/` and `fm/` branches with none of the template's sections, one of them also titled at 76 characters.

The other 43 pass: 18 Dependabot, 4 release-please and 4 bump pull requests under their exemptions, and 17 agent or owner pull requests under every rule.
