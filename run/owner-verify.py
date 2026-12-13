#!/usr/bin/env python3
"""The verifier's judge: whether a head may merge into the default branch, by the base's tier list.

Usage: owner-verify.py --repo OWNER/NAME --pr N --head SHA --base SHA --tree DIR [--review FILE] [--train FILE] [--wait SECONDS]

Reads the pull request, its files, the base's `.github/owner-verify.toml` and
`.github/CODEOWNERS`, the owner's reviews, and the head's workflow runs, their
jobs and its check runs named `checks` live through `gh api`; never a file of
the head. DIR is a git directory holding the base and head commits,
which run/weakening.py reads beside this script; nothing of the head runs.
FILE is the review leg's verdict, `{"head": SHA, "blocking": N}`.

Each changed path, by both names on a rename, takes the first list of the
tier list that covers it, in this order:

  maintainer  passes only with the owner's approval at the head
  workflow    passes when its privilege reader finds no trigger, permission
              or credential changed; anything it cannot read is held
  verified    passes on a review verdict for this head with no blocking
              finding, never for a head outside the repository
  checked     passes
  (unlisted)  maintainer when no list names its top-level entry, so a new
              top-level file or directory waits for the owner; else passes

A weakening that run/weakening.py finds unmatched refuses the whole change.

The head's tests must be shown to have run, and no approval replaces that: the
newest run at the head with event pull_request or pull_request_review of the
workflow at the path the base's tier list names in `ci` (default
.github/workflows/ci.yml, which the base must hold) has, in its latest attempt,
a job `checks` that concluded success;
and every check run named `checks` on the head, from any app, is the check run
of a `checks` job of a pull_request or pull_request_review run of that
workflow at the head. Anyone with a write token can post a check run named
`checks`, so its name and app prove nothing. A push or a review can dispatch the
judge while that run is still going, and nothing dispatches it again when the run
ends, so with --wait SECONDS it re-reads the runs until the newest one has ended
or SECONDS (at most 1200) have passed; a run not ended by then is refused.

The owner's approval at the head passes every route: it counts when the
owner's latest approving, changes-requested or dismissed review on some pull
request at that head into the default branch is APPROVED on that commit, so
the verdict depends on the commit and not on which pull request asked. A
review's commit_id can name a head made after the review, so the approval
counts only when a check suite GitHub created on the head is dated before it.
docs/reference/verifier.md, "The owner-verify judge", owns the design.

With --train FILE, `{"base": SHA, "members": [SHA, ...], "member": I, "head": SHA}`
naming the judged head as member I, the judge also prints the tree rule's
verdict in shadow, which never changes its exit status: member I passes while
main's tip has the tree `git merge-tree` composes from the base and members
before I, on a green run of the base's CI at the train head whose tree is the
whole train's. DIR must then hold the base and every member. docs/reference/verifier.md,
"The tree rule", owns it.

Exit status: 0 pass, 1 refused, 2 could not decide, 3 not enrolled (the base has no
tier list, which the verifier posts as neutral so the pull request that adds one can go green).
"""

import argparse
import base64
import difflib
import json
import os
import re
import subprocess
import sys
import time
import tomllib
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
TIERS = ".github/owner-verify.toml"
OWNERS = ".github/CODEOWNERS"
ROUTES = ("maintainer", "workflow", "verified", "checked")
CI = ".github/workflows/ci.yml"
CI_JOB = "checks"
# The runs of the base's CI at a head whose `checks` job is its genuine verdict.
CI_EVENTS = ("pull_request", "pull_request_review")
# Both lists name what could switch the verifier off, so neither may leave it.
SELF_OWNED = (TIERS, OWNERS)
# A COMMENTED review leaves GitHub's approval state as it was.
DECIDING = {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}
SHA = re.compile(r"^[0-9a-f]{40}$")
# How often a CI run still going is read again, and the longest --wait taken.
POLL = 20
MAX_WAIT = 1200
# No glob, no space, no byte a look-alike could hide in: a listed path is literal.
PATH = re.compile(r"^[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*/?$")


# A workflow's top-level keys that grant nothing; every other one, `on` and
# `permissions` in any spelling included, is privilege and compared whole.
PLAIN_TOP = {"name", "run-name", "jobs", "env", "defaults", "concurrency"}
# Keys at any depth that grant a token's scope or a credential.
GRANTS = re.compile(r"(\s*)(?:-\s+)?(permissions|secrets|environment)\s*:")
# A node starts a line, follows `- `, `: ` or `? `, or follows `[`, `{` or `,`.
NODE = r"(?:^\s*|[-:?]\s+|[\[{,]\s*)"
ANCHOR = re.compile(NODE + r"[&*][^\s\[\]{},&*>]")
RUNS_ON = re.compile(r"\s*(?:-\s+)?runs-on\s*:")
# A runner a GitHub-hosted image names; any other label may be a self-hosted machine.
HOSTED = re.compile(r"^(?:ubuntu|windows|macos)-[A-Za-z0-9.]+(?:-arm)?$")
EXPRESSION = re.compile(r"\$\{\{.*?\}\}")
# What the line reader cannot place on a changed line: (rule, why, whether it
# reads the line whole rather than with its ${{ }} expressions removed).
UNREAD = [
    (
        re.compile(r"\bpermissions\b"),
        "holds `permissions` outside a plain permissions: key",
        True,
    ),
    (re.compile(r"\bsecrets\b"), "names secrets", True),
    (
        re.compile(r"\benvironment['\"]?\s*:"),
        "spells environment outside a plain key",
        True,
    ),
    (re.compile(r"\bself-hosted\b"), "names a self-hosted runner", True),
    (
        re.compile("[\t\u00a0\u2000-\u200b\u2028\u2029\u3000\ufeff]"),
        "holds a tab or a space YAML does not indent with",
        True,
    ),
    (
        re.compile(NODE + r"\{"),
        "opens a flow mapping, which the line reader does not parse",
        False,
    ),
    (
        re.compile(r"^\s*\?(\s|$)"),
        "spells an explicit key, which the line reader does not parse",
        False,
    ),
    (
        re.compile(NODE + r"!"),
        "spells a YAML tag, which the line reader does not parse",
        False,
    ),
    (
        re.compile(r'"[^"]*\\[^"]*"\s*:'),
        "spells an escaped key, which the line reader does not parse",
        False,
    ),
]


class Undecided(Exception):
    pass


class NotEnrolled(Exception):
    pass


def pages(path):
    """Every page of `gh api --paginate path`, each as its parsed JSON."""
    proc = subprocess.run(
        ["gh", "api", "--paginate", path], stdin=subprocess.DEVNULL, capture_output=True
    )
    if proc.returncode:
        err = proc.stderr.decode(errors="replace").strip()
        raise Undecided(f"gh api {path}: {err}")
    # --paginate prints each page's JSON one after another, not one document.
    text, decoder, got, i = proc.stdout.decode(), json.JSONDecoder(), [], 0
    try:
        while i < len(text):
            if text[i].isspace():
                i += 1
                continue
            page, i = decoder.raw_decode(text, i)
            got.append(page)
    except json.JSONDecodeError as e:
        raise Undecided(f"gh api {path}: not JSON ({e})") from e
    return got


def api(path):
    """Every page of `gh api --paginate path`, as one list for an array endpoint."""
    got = pages(path)
    if len(got) == 1 and isinstance(got[0], dict):
        return got[0]
    if not all(isinstance(p, list) for p in got):
        raise Undecided(f"gh api {path}: unexpected response shape")
    return [item for page in got for item in page]


def listed(path, key):
    """Every item under key across the pages of an endpoint that wraps its list in an object."""
    got = pages(path)
    if not got or not all(
        isinstance(p, dict) and isinstance(p.get(key), list) for p in got
    ):
        raise Undecided(f"gh api {path}: no {key} list")
    items = [item for page in got for item in page[key]]
    total = got[0].get("total_count", len(items))
    # The runs endpoint stops at 1000 results, so a shorter list would be a guess.
    if type(total) is not int or len(items) < total:
        raise Undecided(f"gh api {path}: listed {len(items)} of {total} {key}")
    return items


def blob(repo, path, ref):
    """A regular file's bytes at ref; a link, a directory or a file too large to serve is undecided."""
    got = api(f"repos/{repo}/contents/{path}?ref={ref}")
    if not isinstance(got, dict) or got.get("type") != "file":
        raise Undecided(f"{path} at {ref[:12]} is not a regular file")
    if got.get("encoding") != "base64":
        raise Undecided(f"{path} at {ref[:12]} is not served whole (over 1 MB)")
    return base64.b64decode(got.get("content") or "")


def literal_path(entry, where):
    if not isinstance(entry, str) or not PATH.match(entry) or ".." in entry.split("/"):
        raise Undecided(f"{where}: {entry!r} is not a literal repository path")
    return entry


def load_tiers(raw):
    try:
        text = raw.decode("ascii")
        data = tomllib.loads(text)
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise Undecided(f"{TIERS} at the base: {e}") from e
    unknown = set(data) - {"owner", "ci", *ROUTES}
    if unknown:
        raise Undecided(f"{TIERS} at the base: unknown key {sorted(unknown)[0]}")
    owner = data.get("owner")
    if (
        not isinstance(owner, dict)
        or set(owner) != {"login", "id"}
        or not isinstance(owner["login"], str)
        or not re.fullmatch(r"[A-Za-z0-9-]+", owner["login"])
        or type(owner["id"]) is not int
        or owner["id"] <= 0
    ):
        raise Undecided(f"{TIERS} at the base: owner must be {{ login, id }}")
    tiers, seen = {}, set()
    for route in ROUTES:
        entries = data.get(route, [])
        if not isinstance(entries, list):
            raise Undecided(f"{TIERS} at the base: {route} is not a list")
        tiers[route] = [literal_path(e, f"{TIERS} {route}") for e in entries]
        for e in tiers[route]:
            if e in seen:
                raise Undecided(f"{TIERS} at the base: {e} is listed twice")
            seen.add(e)
    tiers["ci"] = literal_path(data.get("ci", CI), f"{TIERS} ci")
    if tiers["ci"].endswith("/"):
        raise Undecided(f"{TIERS} at the base: ci names a directory, not a workflow")
    for must in SELF_OWNED:
        if must not in tiers["maintainer"]:
            raise Undecided(f"{TIERS} at the base: maintainer must list {must}")
    return owner, tiers


def check_owners(raw, owner, maintainer):
    """CODEOWNERS is the native form of the maintainer list; any other shape is undecided."""
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError as e:
        raise Undecided(f"{OWNERS} at the base holds a non-ASCII byte") from e
    patterns = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2 or parts[1] != f"@{owner['login']}":
            raise Undecided(f"{OWNERS}:{n} is not `/<path> @{owner['login']}`")
        if not parts[0].startswith("/"):
            raise Undecided(f"{OWNERS}:{n} is not anchored at the root")
        patterns.append(literal_path(parts[0][1:], f"{OWNERS}:{n}"))
    if len(set(patterns)) != len(patterns) or set(patterns) != set(maintainer):
        missing = sorted(set(maintainer) - set(patterns))
        extra = sorted(set(patterns) - set(maintainer))
        raise Undecided(
            f"{OWNERS} and the maintainer list of {TIERS} differ at the base"
            f" (only in the list: {missing}; only in {OWNERS}: {extra})"
        )


def check_run_id(job):
    url = job.get("check_run_url")
    tail = url.rsplit("/", 1)[-1] if isinstance(url, str) else ""
    if not tail.isdigit():
        raise Undecided(f"job {job.get('id')} names no check run")
    return int(tail)


def ci_ran(repo, head, base, path, wait=0):
    """(notes, failures): whether the base's CI ran at head, and is all that is named checks there."""
    blob(repo, path, base)
    deadline = time.monotonic() + wait
    while True:
        runs = [
            r
            for r in listed(
                f"repos/{repo}/actions/runs?head_sha={head}&per_page=100",
                "workflow_runs",
            )
            if r["head_sha"] == head and r["path"] == path and r["event"] in CI_EVENTS
        ]
        # A review re-runs CI so its record-approval job sees the approval, so the newest
        # run of either event decides: the push's run failed before the approval came.
        newest = max(runs, key=lambda r: r["id"], default=None)
        left = deadline - time.monotonic()
        if newest is None or newest["status"] == "completed" or left <= 0:
            break
        time.sleep(min(POLL, left))
    jobs = {
        r["id"]: listed(
            f"repos/{repo}/actions/runs/{r['id']}/jobs?filter=all&per_page=100", "jobs"
        )
        for r in runs
    }
    notes, failures = [], []
    if newest is None:
        failures.append(f"ci: no {' or '.join(CI_EVENTS)} run of {path} at the head")
    else:
        run = newest
        which = f"run {run['id']} (attempt {run['run_attempt']})"
        mine = [
            j
            for j in jobs[run["id"]]
            if j["name"] == CI_JOB and j["run_attempt"] == run["run_attempt"]
        ]
        # A run's `checks` job needs every other job, so it is listed only once they end.
        if run["status"] != "completed":
            failures.append(
                f"ci: {which} is {run['status']} after waiting {wait}s;"
                " the next push or review judges it again"
            )
        elif len(mine) != 1:
            many = f"{len(mine)} jobs" if mine else "no job"
            failures.append(f"ci: {which} has {many} named {CI_JOB}")
        elif mine[0]["status"] != "completed":
            failures.append(
                f"ci: the {CI_JOB} job of {which} is {mine[0]['status']}; it is judged again once it ends"
            )
        elif mine[0]["conclusion"] != "success":
            failures.append(
                f"ci: the {CI_JOB} job of {which} concluded {mine[0]['conclusion']}"
            )
        else:
            notes.append(f"ci: {which} of {path}: {CI_JOB} concluded success")
    ours = {check_run_id(j) for js in jobs.values() for j in js if j["name"] == CI_JOB}
    for c in listed(
        f"repos/{repo}/commits/{head}/check-runs?check_name={CI_JOB}&filter=all&per_page=100",
        "check_runs",
    ):
        if c["name"] == CI_JOB and c["id"] not in ours:
            app = c.get("app") or {}
            failures.append(
                f"ci: check run {c['id']} named {CI_JOB} from {app.get('slug')} (app {app.get('id')})"
                f" is not the {CI_JOB} job of a run of {path} at the head"
            )
    return notes, failures


def tree_file(tree, rev, path):
    """(mode, text) of path at rev in the git directory tree, or None when it is absent."""

    def git(*args):
        proc = subprocess.run(
            ["git", "--literal-pathspecs", "-C", tree, *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
        )
        if proc.returncode:
            err = proc.stderr.decode(errors="replace").strip()
            raise Undecided(f"git {' '.join(args[:2])} {path}: {err}")
        return proc.stdout

    entry = git("ls-tree", "-z", rev, "--", path).split(b"\0")[0]
    if not entry:
        return None
    mode, kind, oid = entry.split(b"\t", 1)[0].decode().split()
    if mode != "100644" and mode != "100755":
        return mode, None
    try:
        return mode, git("cat-file", "blob", oid).decode("utf-8")
    except UnicodeDecodeError:
        return mode, None


def uncomment(line):
    """The line without a trailing comment; a line with a quote is kept whole, so a `#` in a string hides nothing."""
    if '"' not in line and "'" not in line:
        line = re.sub(r"(^|\s)#.*", "", line)
    return line.rstrip()


def blocks(lines, start):
    """Each line `start` matches, with the more-indented lines after it, by the key it names."""
    out = []
    for i, line in enumerate(lines):
        m = start(line)
        if not m:
            continue
        indent, block = len(line) - len(line.lstrip()), [line.strip()]
        for nested in lines[i + 1 :]:
            if nested and len(nested) - len(nested.lstrip()) <= indent:
                break
            if nested:
                block.append(nested.strip())
        out.append((m, block))
    return out


def privilege(text):
    """{what: blocks} of a workflow: its top-level keys but PLAIN_TOP, and every GRANTS block at any depth."""
    lines = [uncomment(x) for x in text.splitlines()]
    # YAML lets the root mapping sit at any indent, so the root is the shallowest line.
    root = min((len(x) - len(x.lstrip(" ")) for x in lines if x.strip()), default=0)

    def top(x):
        return (
            x.strip()
            and len(x) - len(x.lstrip(" ")) == root
            and x.split(":", 1)[0].strip()
        )

    got = {}
    for key, block in blocks(lines, top):
        if key not in PLAIN_TOP:
            what = "the triggers (on:)" if key == "on" else f"the top-level key {key}"
            got.setdefault(what, []).append(block)
    for m, block in blocks(lines, GRANTS.match):
        article = "an" if m.group(2)[0] == "e" else "a"
        got.setdefault(f"{article} {m.group(2)}: block", []).append(block)
    return got


def workflow_holds(tree, base, head, names):
    """Why a workflow edit is held: each trigger, permission or credential it changes, or what cannot be read."""
    if len(names) > 1:
        return ["a renamed workflow is a new workflow, so its triggers are new"]
    path = names[0]
    if not path.endswith((".yml", ".yaml")):
        return [
            "not a .yml or .yaml workflow, which the privilege reader does not read"
        ]
    old, new = tree_file(tree, base, path), tree_file(tree, head, path)
    if old is None and new is None:
        raise Undecided(f"{path} is at neither the base nor the head of {tree}")
    if old is None:
        return ["a new workflow adds its triggers"]
    if new is None:
        return ["deleting a workflow removes its triggers"]
    for side, (mode, text) in (("base", old), ("head", new)):
        if text is None:
            return [f"is not a regular file at the {side} (mode {mode}) or not UTF-8"]
    a, b = privilege(old[1]), privilege(new[1])
    out = [
        f"{what} changed"
        for what in sorted(set(a) | set(b))
        if a.get(what) != b.get(what)
    ]
    la = [x for x in (uncomment(y) for y in old[1].splitlines()) if x]
    lb = [x for x in (uncomment(y) for y in new[1].splitlines()) if x]
    ops = difflib.SequenceMatcher(None, la, lb, autojunk=False).get_opcodes()
    changed = [
        x for t, i1, i2, j1, j2 in ops if t != "equal" for x in la[i1:i2] + lb[j1:j2]
    ]
    for line in changed:
        if GRANTS.match(line):
            continue  # its block is compared above
        # An expression's braces are not a flow mapping; its words still count.
        bare = EXPRESSION.sub("", line)
        for rule, why, whole in UNREAD:
            if rule.search(line if whole else bare) and why not in out:
                out.append(why)
    if changed and any(ANCHOR.search(x) for x in la + lb):
        out.append("uses a YAML anchor or alias, so any edit may change what it grants")

    def runners(lines):
        return Counter(" ".join(b) for _, b in blocks(lines, RUNS_ON.match))

    if changed and any(EXPRESSION.search(r) for r in runners(lb)):
        out.append("runs on an expression, so an edit elsewhere may move it")
    for runner in runners(lb) - runners(la):
        labels = re.findall(r"[^\s\[\],'\"]+", runner.split(":", 1)[1])
        if not labels or not all(HOSTED.match(x) for x in labels):
            out.append(
                f"runs on {runner.split(':', 1)[1].strip()!r}, not a GitHub-hosted image"
            )
    return out


def unlisted_top(path, tiers):
    top = path.split("/")[0]
    return not any(e.split("/")[0] == top for r in ROUTES for e in tiers[r])


def route_of(path, tiers):
    for route in ROUTES:
        for e in tiers[route]:
            if path == e or (e.endswith("/") and path.startswith(e)):
                return route
    # A new top-level entry is what an attacker adds and CODEOWNERS cannot own
    # without a catch-all glob, which check_owners refuses; so it fails closed.
    return "maintainer" if unlisted_top(path, tiers) else None


def when(stamp, what):
    try:
        return datetime.fromisoformat(stamp)
    except (TypeError, ValueError) as e:
        raise Undecided(f"{what}: {stamp!r} is not a time") from e


def first_seen(repo, head):
    """The earliest created_at GitHub's server set on a check suite of head, or None.

    Statuses would date a head too, but the classify job's token reads checks,
    not statuses, and every head the verifier judges has its CI's check suite.
    """
    suites = listed(
        f"repos/{repo}/commits/{head}/check-suites?per_page=100", "check_suites"
    )
    stamps = [x.get("created_at") for x in suites]
    return (
        min((when(t, f"{head[:12]} check suite created_at"), t) for t in stamps)
        if stamps
        else None
    )


def owner_approved(repo, head, default, owner):
    """The pull request whose owner's latest deciding review is APPROVED on head, and why not.

    A review's commit_id is not the commit the owner saw: GitHub moves it to a
    later head, so a review submitted at 07:44:58 read a merge whose first check
    suite is 12:46:43 (measured 2026-12-08). So the approval counts only when a
    check suite of the head is dated strictly before the review's submitted_at.
    """
    why = []
    for pr in api(f"repos/{repo}/commits/{head}/pulls"):
        if pr["head"]["sha"] != head or pr["base"]["ref"] != default:
            continue
        mine = [
            r
            for r in api(f"repos/{repo}/pulls/{pr['number']}/reviews")
            if (r.get("user") or {}).get("id") == owner["id"]
            and r.get("state") in DECIDING
        ]
        # The endpoint lists reviews in the order they were submitted.
        if not (
            mine and mine[-1]["state"] == "APPROVED" and mine[-1]["commit_id"] == head
        ):
            continue
        at = mine[-1].get("submitted_at")
        submitted = when(at, f"review {mine[-1].get('id')} submitted_at")
        seen = first_seen(repo, head)
        if seen is None:
            why.append(
                f"the approval on pull request {pr['number']} names the head, but GitHub"
                " shows no check suite on the head to date it"
            )
        elif seen[0] < submitted:
            return pr["number"], why
        else:
            why.append(
                f"the approval on pull request {pr['number']} names the head, which GitHub"
                f" first shows at {seen[1]}, after the review at {at}"
            )
    return None, why


def weakening(tree, repo, base, head):
    proc = subprocess.run(
        [
            sys.executable,
            str(HERE / "weakening.py"),
            *("--base", base, "--head", head, "--repo", repo),
        ],
        cwd=tree,
        env={
            **os.environ,
            "GATES_DIR": str(HERE.parent),
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
    )
    lines = [ln for ln in (proc.stdout + proc.stderr).splitlines() if ln.strip()]
    if proc.returncode == 2 or proc.returncode not in (0, 1):
        raise Undecided("; ".join(lines) or f"weakening.py exited {proc.returncode}")
    return proc.returncode == 1, lines


def review_verdict(path, head):
    try:
        got = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        raise Undecided(f"review verdict {path}: {e}") from e
    if (
        not isinstance(got, dict)
        or set(got) != {"head", "blocking"}
        or type(got["blocking"]) is not int
        or got["blocking"] < 0
    ):
        raise Undecided(f"review verdict {path}: not {{head, blocking}}")
    if got["head"] != head:
        raise Undecided(
            f"review verdict {path} is for {str(got['head'])[:12]}, not the head"
        )
    return got["blocking"]


# A composed commit is a scratch object of DIR, so its identity and date are fixed.
COMPOSE_ENV = {
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_SYSTEM": "/dev/null",
    "GIT_AUTHOR_NAME": "owner-verify",
    "GIT_AUTHOR_EMAIL": "owner-verify@invalid",
    "GIT_AUTHOR_DATE": "1970-01-01T00:00:00Z",
    "GIT_COMMITTER_NAME": "owner-verify",
    "GIT_COMMITTER_EMAIL": "owner-verify@invalid",
    "GIT_COMMITTER_DATE": "1970-01-01T00:00:00Z",
}


class NoCompose(Exception):
    pass


def compose(tree, base, members):
    """[T0, ..., Tn]: the base's tree, then the tree after each member is merged in order.

    Each step is `git merge-tree --write-tree` of the train so far with the
    member, at their merge base, as a sequence of merges would give it; the
    step's commit is written to DIR so the next step finds its merge base.
    """

    def git(*argv):
        return subprocess.run(
            ["git", "-C", str(tree), *argv],
            env={**os.environ, **COMPOSE_ENV},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )

    got = git("rev-parse", "--verify", "--end-of-options", f"{base}^{{tree}}")
    if got.returncode:
        raise NoCompose(f"the train's base {base[:12]} is not in the tree")
    trees, at = [got.stdout.strip()], base
    for i, member in enumerate(members, 1):
        merged = git("merge-tree", "--write-tree", "--no-messages", at, member)
        if merged.returncode:
            raise NoCompose(
                f"member {i} ({member[:12]}) does not compose onto the train before it"
            )
        made = merged.stdout.split()[0]
        step = git("commit-tree", made, "-p", at, "-p", member, "-m", f"train {i}")
        if step.returncode:
            raise NoCompose(f"member {i}: {step.stderr.strip()}")
        trees.append(made)
        at = step.stdout.strip()
    return trees


def judge_tree(member, composed, main_tree, runs):
    """(passes, lines): the tree rule for member i of a train, from its composition alone.

    composed is [T0, ..., Tn], the train's base tree and its tree after each
    member; runs are runs of the base's CI as {id, head_sha, tree, conclusion}.
    Member i passes only when the newest run whose tree is Tn concluded
    success, and main's tip has T(i-1), the tree the train gives before
    member i: the equality factory's train checks after each landing.
    """
    n = len(composed) - 1
    if not 1 <= member <= n:
        return False, [f"fail: member {member} is not in a train of {n}"]
    want, final = composed[member - 1], composed[n]
    ours = [r for r in runs if r.get("tree") == final]
    if not ours:
        return False, [
            f"fail: no run of the base's CI has the train's tree {final[:12]}"
        ]
    run = max(ours, key=lambda r: r["id"])
    which = f"run {run['id']} at {str(run.get('head_sha'))[:12]}"
    if run.get("conclusion") != "success":
        return False, [
            f"fail: {which}, the newest of the train's tree {final[:12]}, concluded {run.get('conclusion')}"
        ]
    if main_tree != want:
        return False, [
            f"{which} of the train's tree {final[:12]} concluded success",
            f"fail: main is at tree {main_tree[:12]}, not {want[:12]}, the tree of the train before member {member}",
        ]
    return True, [
        f"{which} of the train's tree {final[:12]} concluded success",
        f"pass: main has the tree of the train before member {member} ({want[:12]})",
    ]


def tree_rule(tree, base, members, member, main_tree, runs):
    """judge_tree over the composition of members onto base in the git directory tree."""
    try:
        composed = compose(tree, base, members)
    except NoCompose as e:
        return False, [f"fail: {e}"]
    return judge_tree(member, composed, main_tree, runs)


def load_train(path, head):
    """The train file, {base, members, member, head}, whose member is the judged head."""
    try:
        got = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        raise Undecided(f"train {path}: {e}") from e
    if (
        not isinstance(got, dict)
        or set(got) != {"base", "members", "member", "head"}
        or not isinstance(got["members"], list)
        or not got["members"]
        or not all(
            isinstance(s, str) and SHA.match(s)
            for s in [got["base"], got["head"], *got["members"]]
        )
        or type(got["member"]) is not int
    ):
        raise Undecided(
            f"train {path}: not {{base, members, member, head}} of 40-hex commits"
        )
    if (
        not 1 <= got["member"] <= len(got["members"])
        or got["members"][got["member"] - 1] != head
    ):
        raise Undecided(
            f"train {path}: its member {got['member']} is not the judged head {head[:12]}"
        )
    return got


def tree_shadow(args, repo, default, ci):
    """The tree rule's lines, judged in shadow: they never change the exit status."""
    try:
        train = load_train(args.train, args.head)
        branch = api(f"repos/{repo}/branches/{default}")
        main_tree = branch["commit"]["commit"]["tree"]["sha"]
        runs = [
            {
                "id": r["id"],
                "head_sha": r["head_sha"],
                "tree": (r.get("head_commit") or {}).get("tree_id"),
                "conclusion": r.get("conclusion"),
            }
            for r in listed(
                f"repos/{repo}/actions/runs?head_sha={train['head']}&per_page=100",
                "workflow_runs",
            )
            if r["head_sha"] == train["head"] and r["path"] == ci
        ]
        _, lines = tree_rule(
            args.tree, train["base"], train["members"], train["member"], main_tree, runs
        )
    except (Undecided, KeyError, TypeError) as e:
        lines = [f"could not decide: {e}"]
    return [f"tree rule (shadow): {ln}" for ln in lines]


def decide(args):
    repo, head, base = args.repo, args.head, args.base
    default = api(f"repos/{repo}")["default_branch"]
    pr = api(f"repos/{repo}/pulls/{args.pr}")
    if pr["base"]["ref"] != default:
        return 1, [
            f"refused: the base is {pr['base']['ref']}, not {default}; the verdict is only ever against the default branch"
        ]
    if pr["head"]["sha"] != head or pr["base"]["sha"] != base:
        return 1, [
            f"refused: this run is for {head[:12]} on {base[:12]}, but the pull request is now"
            f" {pr['head']['sha'][:12]} on {pr['base']['sha'][:12]}; the run for those decides"
        ]
    try:
        raw = blob(repo, TIERS, base)
    except Undecided as e:
        # Only GitHub's plain Not Found on this one read: the contents API's answer for an
        # absent path. A 404 with another message (no commit for the ref), a 5xx, a 401,
        # a timeout or a non-file stays undecided.
        if str(e).endswith(": gh: Not Found (HTTP 404)"):
            raise NotEnrolled(f"not enrolled: no {TIERS} at {base}") from e
        raise
    owner, tiers = load_tiers(raw)
    check_owners(blob(repo, OWNERS, base), owner, tiers["maintainer"])
    ci_notes, ci_failures = ci_ran(repo, head, base, tiers["ci"], args.wait)
    if args.train:
        ci_notes += tree_shadow(args, repo, default, tiers["ci"])
    files = api(f"repos/{repo}/pulls/{args.pr}/files")
    if len(files) < pr["changed_files"]:
        # The files endpoint stops at 3000, so an unlisted verdict would be a guess.
        raise Undecided(f"listed {len(files)} of {pr['changed_files']} changed files")

    held, verified, notes = [], [], []
    for f in files:
        names = [n for n in (f.get("filename"), f.get("previous_filename")) if n]
        routes = [r for r in (route_of(n, tiers) for n in names) if r]
        route = min(routes, key=ROUTES.index, default=None)
        shown = " <- ".join(names)
        if route == "maintainer":
            why = (
                "no list names its top-level entry, so it needs"
                if any(unlisted_top(n, tiers) for n in names)
                else "needs"
            )
            held.append(f"maintainer {shown}: {why} the owner's approval at the head")
        elif route == "workflow":
            why = workflow_holds(args.tree, base, head, names)
            held += [f"workflow {shown}: {w}" for w in why]
            if not why:
                notes.append(
                    f"workflow {shown}: no trigger, permission or credential changed"
                )
        elif route == "verified":
            verified.append(shown)
        elif route == "checked":
            notes.append(f"checked {shown}: passes on this check")
    weakened, wlines = weakening(args.tree, repo, base, head)
    notes.extend(wlines)
    if weakened:
        held.append(
            "weakening: an unmatched weakening above needs the owner's approval"
        )

    if verified:
        fork = (pr["head"].get("repo") or {}).get("full_name") != repo
        if fork or not args.review:
            why = (
                "a head outside the repository gets the deterministic verdict alone"
                if fork
                else "no review verdict was given"
            )
            held += [
                f"verified {p}: {why}, so it needs the owner's approval"
                for p in verified
            ]
        elif blocking := review_verdict(args.review, head):
            held += [
                f"verified {p}: the review holds {blocking} blocking finding(s)"
                for p in verified
            ]
        else:
            notes += [
                f"verified {p}: the review holds no blocking finding" for p in verified
            ]

    notes.extend(ci_notes)
    if ci_failures:
        # No approval stands in for tests that did not run.
        return 1, [
            *notes,
            *held,
            *ci_failures,
            f"refused: the head's tests are not shown to have run at {head[:12]}",
        ]
    if not held:
        return 0, [*notes, f"pass: {head[:12]} needs nothing more"]
    number, why = owner_approved(repo, head, default, owner)
    if number:
        return 0, [
            *notes,
            *held,
            f"pass: {owner['login']} approved {head[:12]} on pull request {number}",
        ]
    lines = [*notes, *held, *why]
    if pr["user"].get("id") == owner["id"]:
        lines.append(
            f"opened under the owner's login, whose own pull request {owner['login']} cannot approve;"
            " reopen it as the builder App"
        )
    return 1, [
        *lines,
        f"refused: {len(held)} item(s) above need {owner['login']}'s approval at {head[:12]}",
    ]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--pr", required=True)
    ap.add_argument("--head", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--tree", required=True)
    ap.add_argument("--review")
    ap.add_argument("--train")
    ap.add_argument("--wait", type=int, default=0)
    args = ap.parse_args()
    if not 0 <= args.wait <= MAX_WAIT:
        print(
            f"owner-verify: could not decide: --wait must be 0 to {MAX_WAIT} seconds",
            file=sys.stderr,
        )
        return 2
    if (
        not args.pr.isdigit()
        or not SHA.match(args.head)
        or not SHA.match(args.base)
        or not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", args.repo)
    ):
        print(
            "owner-verify: could not decide: --pr must be digits, --head and --base 40 hex, --repo OWNER/NAME",
            file=sys.stderr,
        )
        return 2
    try:
        code, lines = decide(args)
    except NotEnrolled as e:
        print(f"owner-verify: {e}")
        return 3
    except (Undecided, KeyError, TypeError) as e:
        print(f"owner-verify: could not decide: {e}", file=sys.stderr)
        return 2
    for line in lines:
        print(f"owner-verify: {line}", file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
