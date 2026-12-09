#!/usr/bin/env python3
"""Judge a pull request's title, body and head branch against the fleet's convention.

Usage: pr-conventions.py EVENT.json

EVENT.json is a pull_request event as the runner holds it at $GITHUB_EVENT_PATH;
nothing else is read, and nothing is fetched. Exit status: 0 clean, or an event
with no pull request; 1 a finding; 2 could not decide. Each finding is one line:

title    A Conventional Commits subject, `<type>(<scope>)!: <subject>`, the type
         one of TYPES, at most 72 characters and no trailing period: ~/STANDARDS.md,
         "Commits", which owns the list. A squash merge makes the title the subject,
         with " (#<number>)" after it, so the 72 count that suffix.
body     The sections of .github/PULL_REQUEST_TEMPLATE.md, read from this gates
         checkout rather than the pull request's tree: each required section
         present once, in order, filled, a fenced block where the template has
         one, and no template comment or `{{field}}` left in the prose. The rules
         are `repo-standard body pr`'s; then run/pr-text.py over title and body.
branch   `<type>/<lowercase-slug>`, BRANCH_TYPES, repo-standard's `branches` rule.

Bots are known by login AND numeric id, so a look-alike account exempts nothing:

dependabot[bot]       title type only (its length is the tool's); branch dependabot/;
                      body not checked: it is generated release notes.
github-actions[bot]   on a release-please-- head, which is how release-please opens
                      its pull request with the workflow token: title type only;
                      body not checked. On any other head, every rule.
run/bump-identity     on a gates-lock/ head, the pull request bin/gates.py opens:
                      title, branch gates-lock/<12 hex>, and run/pr-text.py on the
                      body, whose shape bin/gates.py writes. On any other head, the
                      same App is an agent and meets every rule.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / ".github/PULL_REQUEST_TEMPLATE.md"
PR_TEXT = HERE / "pr-text.py"
BUMP_IDENTITY = HERE / "bump-identity"
MAX_BYTES = 25_000_000
TITLE_MAX = 72
TYPES = ("fix", "feat", "docs", "chore", "deps", "ci", "test", "perf", "refactor")
TITLE = re.compile(r"^(?P<type>[A-Za-z]+)(?:\([^()\s]+\))?!?: \S")
BRANCH_TYPES = "feat|fix|docs|chore|ci|test|refactor|perf|build|deps|revert|security"
BRANCH_NAME = re.compile(rf"^({BRANCH_TYPES})/[a-z0-9._-]+$")
DEPENDABOT = ("dependabot[bot]", 49699333)
ACTIONS = ("github-actions[bot]", 41898282)


class Undecided(Exception):
    pass


def markdown_sections(text, level):
    """[(heading, body)] for headings of exactly `level` outside fenced code."""
    marker = "#" * level + " "
    out, fenced = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        if not fenced and line.startswith(marker):
            out.append([line[len(marker) :].strip(), ""])
        elif out:
            out[-1][1] += line + "\n"
    return [tuple(s) for s in out]


def template_sections(text, level):
    """[(heading, optional, needs_fence)] for each heading of `level` in a Markdown template."""
    return [
        (heading, "<!-- optional -->" in part, "```" in part)
        for heading, part in markdown_sections(text, level)
    ]


def shape_findings(sections, text, level, titled=False):
    """Every way a body departs from its template's (heading, optional, needs_fence) list."""
    findings = []
    if titled:
        first = next((line for line in text.splitlines() if line.strip()), "")
        if not re.match(r"^# \S", re.sub(r"<!--.*?-->", "", first).strip()):
            findings.append(
                "title: the first line must be a `# ` heading naming the subject"
            )
    # Pasted output in a fence, or a code span naming the syntax, may hold `<!--` or `{{`
    # of its own; only prose is the template's.
    prose = re.sub(r"^```.*?^```[^\n]*$", "", text, flags=re.S | re.M)
    prose = re.sub(r"`[^`\n]+`", "", prose)
    if "<!--" in prose:
        findings.append(
            "guidance: a template comment is still in the body; replace each with content"
        )
    if re.search(r"\{\{[a-z_]+\}\}", prose):
        findings.append("field: an unrendered `{{...}}` field is still in the body")
    found = markdown_sections(text, level)
    names = [h for h, _ in found]
    order = []
    for heading, optional, needs_fence in sections:
        count = names.count(heading)
        if count > 1:
            findings.append(f"section {heading!r}: appears {count} times")
        if count == 0:
            if not optional:
                findings.append(f"section {heading!r}: missing")
            continue
        order.append(names.index(heading))
        content = dict(found)[heading]
        filled = re.sub(r"<!--.*?-->", "", content, flags=re.S).strip()
        if not optional and filled in ("", "_No response_"):
            findings.append(f"section {heading!r}: empty")
        if needs_fence and not re.search(
            r"```[^\n]*\n\s*\S[^\n]*\n.*?```", content, flags=re.S
        ):
            findings.append(
                f"section {heading!r}: needs a fenced block holding the pasted output or commands"
            )
    if order != sorted(order):
        findings.append(
            "order: sections must follow the template: "
            + ", ".join(h for h, _, _ in sections)
        )
    return findings


def pr_text(title, body):
    """run/pr-text.py's lines, run rather than copied so the two cannot disagree."""
    out = subprocess.run(
        [sys.executable, str(PR_TEXT)],
        input=json.dumps({"title": title, "body": body}),
        capture_output=True,
        text=True,
    )
    found = [
        line
        for line in out.stdout.splitlines()
        if re.match(r"pr-text: (title|body):", line)
    ]
    if out.returncode == 0 or (out.returncode == 1 and found):
        return found
    raise Undecided(f"pr-text.py exited {out.returncode}: {out.stderr.strip()}")


def title_findings(title, number, length=True):
    found = []
    m = TITLE.match(title)
    if not m:
        return [
            "title: must start `<type>: ` or `<type>(<scope>): `, as a commit subject does"
        ]
    if m.group("type") not in TYPES:
        found.append(
            f"title: type {m.group('type')!r} is not one of {', '.join(TYPES)}"
        )
    subject = f"{title} (#{number})"
    if length and len(subject) > TITLE_MAX:
        found.append(
            f'title: {len(subject)} characters with the " (#{number})" a squash adds, over {TITLE_MAX}'
        )
    if length and title.rstrip().endswith("."):
        found.append("title: ends in a period")
    return found


def bump_identity():
    for line in BUMP_IDENTITY.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            login, uid = line.split()
            return login, int(uid)
    return None


def judge(pr):
    """(class line, findings) for one pull request object."""
    try:
        title, head, number = pr["title"], pr["head"]["ref"], int(pr["number"])
        user = (pr["user"]["login"], int(pr["user"]["id"]))
        body = pr.get("body") or ""
        if not all(isinstance(v, str) for v in (title, head, body)):
            raise TypeError("title, body and head.ref must be strings")
    except (KeyError, TypeError, ValueError) as e:
        raise Undecided(f"the event's pull request lacks a field: {e!r}") from e
    who = f"author {user[0]} ({user[1]})"
    if user == DEPENDABOT:
        found = title_findings(title, number, length=False)
        if not head.startswith("dependabot/"):
            found.append(f"branch: {head!r} is not under dependabot/")
        return f"{who} is Dependabot: body not checked", found
    if user == ACTIONS and head.startswith("release-please--"):
        return f"{who} is release-please: body not checked", title_findings(
            title, number, length=False
        )
    if user == bump_identity() and head.startswith("gates-lock/"):
        found = title_findings(title, number)
        if not re.fullmatch(r"gates-lock/[0-9a-f]{12}", head):
            found.append(f"branch: {head!r} is not gates-lock/<12 hex>")
        return (
            f"{who} is gates bump: body checked by the text scan only",
            found + pr_text(title, body),
        )
    try:
        sections = template_sections(TEMPLATE.read_text(), 2)
    except OSError as e:
        raise Undecided(f"cannot read the template {TEMPLATE}: {e}") from e
    found = title_findings(title, number)
    found += [f"body: {f}" for f in shape_findings(sections, body, 2)]
    if not BRANCH_NAME.match(head):
        found.append(
            f"branch: {head!r} does not match <type>/<lowercase-slug>, type one of "
            + BRANCH_TYPES.replace("|", ", ")
        )
    return f"{who}: every rule", found + pr_text(title, body)


def main(argv):
    if len(argv) != 1:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        with open(argv[0], "rb") as f:
            raw = f.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise Undecided(f"the event is over {MAX_BYTES} bytes")
        event = json.loads(raw.decode())
        if not isinstance(event, dict):
            raise Undecided("the event is not a JSON object")
        if "pull_request" not in event:
            print("pr-conventions: not a pull_request event, nothing to check")
            return 0
        who, found = judge(event["pull_request"])
    except (OSError, ValueError, Undecided) as e:
        print(f"pr-conventions: cannot decide: {e}", file=sys.stderr)
        return 2
    print(f"pr-conventions: {who}")
    for line in found:
        print(line if line.startswith("pr-text: ") else f"pr-conventions: {line}")
    if found:
        print(f"pr-conventions: {len(found)} finding(s)")
        return 1
    print("pr-conventions: title, body and branch follow the convention")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
