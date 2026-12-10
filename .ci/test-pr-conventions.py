#!/usr/bin/env python3
"""Regression tests for run/pr-conventions.py, and its row in shadow under run/gate.py.

    .ci/test-pr-conventions.py

Each case writes a pull_request event, as the runner's GITHUB_EVENT_PATH holds it,
and requires the script's exit status and, for a refusal, a line of its output.
The bump identity is read from run/bump-identity, the file the script reads, so a
change of builder App moves both together.
"""

import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GATE = ROOT / "run/pr-conventions.py"
RUNNER = ROOT / "run/gate.py"
ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_SYSTEM": "/dev/null",
    "GIT_AUTHOR_NAME": "fixture",
    "GIT_AUTHOR_EMAIL": "fixture@invalid",
    "GIT_COMMITTER_NAME": "fixture",
    "GIT_COMMITTER_EMAIL": "fixture@invalid",
    "PYTHONDONTWRITEBYTECODE": "1",
}
workdir = tempfile.mkdtemp()
DASH = "\u2014"
BUMP_LOGIN, BUMP_ID = next(
    line.split()
    for line in (ROOT / "run/bump-identity").read_text().splitlines()
    if line.strip() and not line.startswith("#")
)
AGENT = {"login": BUMP_LOGIN, "id": int(BUMP_ID)}
OWNER = {"login": "someone", "id": 1001}
DEPENDABOT = {"login": "dependabot[bot]", "id": 49699333}
ACTIONS = {"login": "github-actions[bot]", "id": 41898282}

BODY = """## What this is for

The fleet's pull request text is a convention, not a check.

## What changed

A script judges the title, the body and the branch.

## Test plan

```text
$ python3 .ci/test-pr-conventions.py
ok
```

## Tests removed or weakened

None.
"""
DEPENDABOT_BODY = (
    "Bumps [vitest](https://example.invalid) from 3.2.7 to 4.1.11.\n"
    "<details>\n<summary>Release notes</summary>\n"
    "Fixes CVE-2026-12345 \u2014 see the advisory.\n</details>\n"
)
RELEASE_BODY = ":robot: I have created a release *beep* *boop*\n---\n## 0.1.1\n"
BUMP_BODY = (
    "Moves .github/gates.lock from 1111111 to 2222222 (v8), with the copies "
    ".ci/gitleaks/sync.sh writes.\n\nStage: fleet\n"
)


def event(title, body, head, user):
    return {
        "action": "opened",
        "number": 7,
        "pull_request": {
            "number": 7,
            "title": title,
            "body": body,
            "head": {"ref": head, "sha": "0" * 40},
            "base": {"ref": "main", "sha": "1" * 40},
            "user": {
                **user,
                "type": "Bot" if user["login"].endswith("[bot]") else "User",
            },
        },
    }


def without(text, heading):
    """BODY with one `## ` section removed."""
    parts = text.split("## ")
    return "## ".join(p for p in parts if not p.startswith(heading))


# (name, event or raw text, want exit, a line the output must carry, a text it must not carry)
CASES = [
    (
        "an agent pull request on a typed branch passes",
        event(
            "feat(pr): check the title, body and branch",
            BODY,
            "feat/pr-conventions",
            AGENT,
        ),
        0,
        "pr-conventions: title, body and branch follow the convention",
        None,
    ),
    (
        "an owner pull request is held to the same rules",
        event("fix: the thing", BODY, "fix/the-thing", OWNER),
        0,
        None,
        None,
    ),
    (
        "a body with no test plan",
        event("feat: a thing", without(BODY, "Test plan"), "feat/a-thing", AGENT),
        1,
        "pr-conventions: body: section 'Test plan': missing",
        None,
    ),
    (
        "a body still holding the template's comments",
        event(
            "feat: a thing",
            (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(),
            "feat/a-thing",
            AGENT,
        ),
        1,
        "pr-conventions: body: guidance: a template comment is still in the body",
        None,
    ),
    (
        "a test plan with no fenced output",
        event(
            "feat: a thing",
            BODY.replace(
                "```text\n$ python3 .ci/test-pr-conventions.py\nok\n```\n", "It ran.\n"
            ),
            "feat/a-thing",
            AGENT,
        ),
        1,
        "section 'Test plan': needs a fenced block",
        None,
    ),
    (
        "sections out of the template's order",
        event(
            "feat: a thing",
            without(BODY, "What this is for") + "\n## What this is for\n\nA reason.\n",
            "feat/a-thing",
            AGENT,
        ),
        1,
        "pr-conventions: body: order:",
        None,
    ),
    (
        "an em dash in the body is the text scan's finding",
        event(
            "feat: a thing",
            BODY.replace("A script judges", f"A script {DASH} judges"),
            "feat/a-thing",
            AGENT,
        ),
        1,
        "pr-text: body:7: em-dash",
        None,
    ),
    (
        "a title with no type",
        event("Add a thing", BODY, "feat/a-thing", AGENT),
        1,
        "pr-conventions: title: must start `<type>: ` or `<type>(<scope>): `",
        None,
    ),
    (
        "a type outside the list",
        event("feature(pr): add a thing", BODY, "feat/a-thing", AGENT),
        1,
        "pr-conventions: title: type 'feature' is not one of",
        None,
    ),
    (
        "a breaking change marker is a type",
        event("feat(api)!: drop the old flag", BODY, "feat/drop-flag", AGENT),
        0,
        None,
        None,
    ),
    (
        "a title over 72 characters",
        event("feat: " + "x" * 67, BODY, "feat/a-thing", AGENT),
        1,
        'pr-conventions: title: 78 characters with the " (#7)" a squash adds, over 72',
        None,
    ),
    (
        "a title of 70 characters, over 72 once the squash adds its number",
        event("feat: " + "x" * 64, BODY, "feat/a-thing", AGENT),
        1,
        'pr-conventions: title: 75 characters with the " (#7)" a squash adds, over 72',
        None,
    ),
    (
        "a title of 67 characters, 72 with its number",
        event("feat: " + "x" * 61, BODY, "feat/a-thing", AGENT),
        0,
        None,
        None,
    ),
    (
        "a title ending in a period",
        event("fix: the thing.", BODY, "fix/the-thing", AGENT),
        1,
        "pr-conventions: title: ends in a period",
        None,
    ),
    (
        "a misnamed branch",
        event("fix: the thing", BODY, "claude/session-9dyyhx", OWNER),
        1,
        "pr-conventions: branch: 'claude/session-9dyyhx' does not match <type>/<lowercase-slug>",
        None,
    ),
    (
        "an uppercase branch slug",
        event("fix: the thing", BODY, "fix/The-Thing", AGENT),
        1,
        "pr-conventions: branch:",
        None,
    ),
    (
        "a Dependabot pull request: its body is not ours to judge",
        event(
            "ci: bump vitest from 3.2.7 to 4.1.11 in the github-actions group across 1 directory",
            DEPENDABOT_BODY,
            "dependabot/npm_and_yarn/vitest-4.1.11",
            DEPENDABOT,
        ),
        0,
        "pr-conventions: author dependabot[bot] (49699333) is Dependabot: body not checked",
        "em-dash",
    ),
    (
        "a Dependabot title still needs a listed type",
        event(
            "build(deps): bump ws and wrangler",
            DEPENDABOT_BODY,
            "dependabot/npm_and_yarn/multi-51344c5088",
            DEPENDABOT,
        ),
        1,
        "pr-conventions: title: type 'build' is not one of",
        None,
    ),
    (
        "a Dependabot login with another id is no exemption",
        event(
            "ci: bump vitest",
            DEPENDABOT_BODY,
            "dependabot/npm_and_yarn/vitest-4.1.11",
            {"login": "dependabot[bot]", "id": 5},
        ),
        1,
        "pr-conventions: body: section 'What this is for': missing",
        None,
    ),
    (
        "a Dependabot branch name is no exemption for anyone else",
        event(
            "ci: bump vitest",
            DEPENDABOT_BODY,
            "dependabot/npm_and_yarn/vitest-4.1.11",
            OWNER,
        ),
        1,
        "pr-conventions: branch: 'dependabot/npm_and_yarn/vitest-4.1.11' does not match",
        None,
    ),
    (
        "a release-please pull request",
        event(
            "chore(main): release 0.1.1",
            RELEASE_BODY,
            "release-please--branches--main--components--x",
            ACTIONS,
        ),
        0,
        "is release-please: body not checked",
        None,
    ),
    (
        "github-actions on another branch is held to every rule",
        event("chore: tidy", RELEASE_BODY, "chore/tidy", ACTIONS),
        1,
        "pr-conventions: body: section",
        None,
    ),
    (
        "a gates bump pull request: title and text scan, no template",
        event(
            "chore(gates): lock gates at 7c07f96851a2 (v8)",
            BUMP_BODY,
            "gates-lock/7c07f96851a2",
            AGENT,
        ),
        0,
        "is gates bump: body checked by the text scan only",
        None,
    ),
    (
        "a gates bump body still gets the text scan",
        event(
            "chore(gates): lock gates at 7c07f96851a2 (v8)",
            BUMP_BODY + f"Roll back {DASH} later.\n",
            "gates-lock/7c07f96851a2",
            AGENT,
        ),
        1,
        "pr-text: body:4: em-dash",
        None,
    ),
    (
        "a gates-lock branch that is not a 12-hex commit",
        event("chore(gates): lock gates", BUMP_BODY, "gates-lock/next", AGENT),
        1,
        "pr-conventions: branch: 'gates-lock/next' is not gates-lock/<12 hex>",
        None,
    ),
    (
        "a gates-lock branch from another author is no exemption",
        event(
            "chore(gates): lock gates at 7c07f96851a2 (v8)",
            BUMP_BODY,
            "gates-lock/7c07f96851a2",
            OWNER,
        ),
        1,
        "pr-conventions: body: section 'What this is for': missing",
        None,
    ),
    (
        "a null body is an empty body",
        event("feat: a thing", None, "feat/a-thing", AGENT),
        1,
        "section 'What this is for': missing",
        None,
    ),
    (
        "an event with no pull request",
        {"action": "workflow_dispatch"},
        0,
        "not a pull_request event",
        None,
    ),
    ("an event that is not JSON", "not json", 2, "pr-conventions: cannot decide", None),
    (
        "a pull request with no head",
        {"pull_request": {"title": "feat: a", "body": "", "user": AGENT}},
        2,
        "pr-conventions: cannot decide",
        None,
    ),
]


def run(*args, cwd, env=ENV):
    proc = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


def expect(index, name, payload, want, finding, absent):
    path = Path(workdir) / f"event-{index}.json"
    path.write_text(payload if isinstance(payload, str) else json.dumps(payload))
    rc, out = run(sys.executable, str(GATE), str(path), cwd=workdir)
    if rc != want:
        return f"{name}: exit {rc}, wanted {want}:\n{out}"
    if finding and finding not in out:
        return f"{name}: output does not carry {finding!r}:\n{out}"
    if absent and absent in out:
        return f"{name}: output carries {absent!r}:\n{out}"
    return None


def no_argument():
    rc, out = run(sys.executable, str(GATE), cwd=workdir)
    return None if rc == 2 else f"no event path: exit {rc}, wanted 2:\n{out}"


ROW = """
[[gate]]
id = "pr-conventions"
inputs = ["**"]
tools = {{ pull-request = 'git hash-object "$GITHUB_EVENT_PATH"' }}
run = 'python3 "$GATES_DIR/run/pr-conventions.py" "$GITHUB_EVENT_PATH"'
shadow_since = {since}
"""


def under_the_runner():
    """The event is not in the tree, so the probe must re-key a verdict when only the event changes,
    and a red row in its shadow window folds to `shadow`, never a block."""
    root = Path(tempfile.mkdtemp(dir=workdir))
    repo, store, path = root / "repo", root / "store", root / "event.json"
    (repo / ".github").mkdir(parents=True)
    today = datetime.datetime.now(datetime.UTC).date().isoformat()
    (repo / ".github/gates.toml").write_text(ROW.format(since=today))
    (repo / "a.txt").write_text("one\n")
    env = {**ENV, "GATES_DIR": str(ROOT), "GITHUB_EVENT_PATH": str(path)}
    run("git", "init", "-q", "--template=", "-b", "main", cwd=repo)
    run("git", "add", "-A", cwd=repo)
    run("git", "commit", "-qm", "base", cwd=repo)
    run("git", "tag", "base", cwd=repo)
    (repo / "a.txt").write_text("two\n")
    run("git", "commit", "-qam", "change", cwd=repo)
    args = ("--base", "base", "--store", str(store))

    path.write_text(json.dumps(event("feat: a thing", BODY, "feat/a-thing", AGENT)))
    run(sys.executable, str(RUNNER), "run", *args, cwd=repo, env=env)
    path.write_text(json.dumps(event("feat: a thing", BODY, "claude/a-thing", AGENT)))
    run_rc, _ = run(sys.executable, str(RUNNER), "run", *args, cwd=repo, env=env)
    fold_rc, out = run(sys.executable, str(RUNNER), "fold", *args, cwd=repo, env=env)
    got = [
        (r["verdict"], r["reused_from"])
        for r in map(json.loads, (store / "records.jsonl").read_text().splitlines())
    ]
    if got != [("pass", None), ("fail", None)]:
        return f"after the event changed on the same tree the records were {got}, wanted a pass then a fresh fail"
    if (
        run_rc != 0
        or fold_rc != 0
        or "shadow pr-conventions: fail: exit 1 (in shadow since" not in out
    ):
        return f"a red row in its shadow window: run {run_rc}, fold {fold_rc}:\n{out}"
    return None


def main():
    failures = [expect(i, *case) for i, case in enumerate(CASES)]
    failures += [no_argument(), under_the_runner()]
    failures = [f for f in failures if f]
    total = len(CASES) + 2
    for f in failures:
        print(f"FAIL {f}", file=sys.stderr)
    print(f"test-pr-conventions: {total - len(failures)} of {total} cases passed")
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    finally:
        # Best effort: the fixtures are throwaway and a leftover only costs disk.
        shutil.rmtree(workdir, ignore_errors=True)
