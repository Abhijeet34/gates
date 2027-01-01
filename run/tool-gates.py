#!/usr/bin/env python3
"""Run a pinned external tool as a gate: a refusal is typed, never a quiet pass.

Usage: tool-gates.py zizmor|actionlint|osv|osv-stamp [root]    (default root: the current directory)

zizmor      zizmor, offline, over .github/workflows (default persona), with no
            configuration file and no inline ignore read. An `unpinned-uses`
            finding is dropped only when a `moving-ref` record of
            $GATES_DIR/policy/relaxations.toml covers that ref for
            $GITHUB_REPOSITORY, as run/weakening.py matches it.
actionlint  actionlint over the same files, with shellcheck and pyflakes switched
            off so the verdict does not depend on what else the machine has. Two
            valid features its tables lack pass: JOB_IDENTITY and ALERTS_SCOPE.
osv         OSV-Scanner over the tree against a local database, no network.
            An npm lockfile entry (under node_modules/, or in a v1 dependencies
            map) with a version, no resolved URL and no link is refused as
            undecided: 2.7.0 skips it as local. The tool is told to read files a
            .gitignore names, and "no package source" on a tree that holds any file
            named in PACKAGE_SOURCES is refused rather than passed.

None of the three reads configuration or ignore lists from the tree under review,
which a change could otherwise add to silence the finding that gates it. osv and actionlint are
handed a file under policy/ of this repository, and zizmor is handed none. Any
ignore belongs in that file, which security design 7.2's surface protects.
osv-stamp   Print today's UTC date and the size and mtime of each database file, as
            the runner's cache-key probe: a verdict is reused only within a day
            and only against the database it was judged on, so a pass cannot
            outlive the database going stale.

Exit status: 0 pass, 1 the tool found something, 2 could not decide. Every exit 2
prints `tool-gates: refused (TYPE): ...`, and TYPE is one of:

missing-tool      the tool is not on PATH.
wrong-version     the tool's version is not the one pinned in PINS.
missing-database  osv: the database directory is unset, holds no all.zip, or lacks
                  the ecosystem of a lockfile in the tree.
stale-database    osv: the oldest all.zip is older than MAX_DB_AGE_DAYS.
undecided         zizmor: an `unpinned-uses` finding with GATES_DIR or
                  GITHUB_REPOSITORY unset, or a policy file that fails its schema.
                  osv: a lockfile the tool would read as clean without judging all
                  of it (see above), one that cannot be parsed, or a tree that
                  holds a PACKAGE_SOURCES file on which the tool found no package
                  source.
tool-error        the tool crashed, timed out or exited with a status that means
                  neither pass nor finding.

The pins live here and nowhere else; docs/reference/tool-rows.md, "The tool rows", owns the install
and database-refresh steps. Fetching the database is not this script's job: it
runs with no network, so a database it cannot find is a refusal.
"""

import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

PINS = {"zizmor": "1.29.0", "actionlint": "1.7.12", "osv-scanner": "2.7.0"}
DB_ENV = "OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY"
MAX_DB_AGE_DAYS = 7
TIMEOUT = 120
WORKFLOWS = ".github/workflows"
POLICY = Path(__file__).resolve().parent.parent / "policy"
# zizmor exits 10 to 14 by the highest severity it found; 1 and 2 are its own errors.
ZIZMOR_FINDINGS = range(10, 15)
# Two valid features the tables of actionlint 1.7.12 lack; delete each with the pin that adds it.
# The properties are strings of the job context, as job.status is, so reading them as that one
# keeps every other check of the value: https://github.com/rhysd/actionlint/issues/705
JOB_IDENTITY = re.compile(r"(?<![\w.-])job\.workflow_(?:sha|repository)(?![\w-])")
# GitHub documents `read` and `none` for this scope, and actionlint reads the level of no scope
# it does not know: https://github.com/rhysd/actionlint/issues/666
ALERTS_REFUSED = re.compile(
    r'.+?:(\d+):(\d+): unknown permission scope "vulnerability-alerts"\. '
)
ALERTS_SCOPE = re.compile(
    r"""(["']?)vulnerability-alerts\1\s*:\s+(["']?)(?:read|none)\2\s*(?:[,}]|\s#|$)"""
)
NPM_LOCKS = ("package-lock.json", "npm-shrinkwrap.json")
OSV_FINDINGS, OSV_NO_PACKAGES, OSV_ERROR = 1, 128, 127
# The names osv-scanner 2.7.0 reads as package source by default (presets lockfile, sbom and
# directory); `*` matches any run of characters. lockfiles() is the only reader.
PACKAGE_SOURCES = (
    "package-lock.json",
    "npm-shrinkwrap.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lock",
    "deno.lock",
    "Cargo.lock",
    "go.mod",
    "pom.xml",
    "gradle.lockfile",
    "buildscript-gradle.lockfile",
    "verification-metadata.xml",
    "composer.lock",
    "Gemfile.lock",
    "gems.locked",
    "mix.lock",
    "pubspec.lock",
    "renv.lock",
    "conan.lock",
    "packages.lock.json",
    "packages.config",
    "*.deps.json",
    "poetry.lock",
    "Pipfile.lock",
    "uv.lock",
    "pdm.lock",
    "pylock.toml",
    "pylock.*.toml",
    "requirements*.txt",
    "cabal.project.freeze",
    "stack.yaml.lock",
    "Package.resolved",
    "Podfile.lock",
    "*.cdx.json",
    "*.cdx.xml",
    "*.spdx.json",
    "*.spdx",
)


class Refused(Exception):
    def __init__(self, kind, detail):
        super().__init__(detail)
        self.kind = kind


def tool(name):
    """Path of `name` once its version is the pinned one."""
    path = shutil.which(name)
    if path is None:
        raise Refused(
            "missing-tool",
            f"{name} is not on PATH (pinned {PINS[name]}; install steps in docs/reference/tool-rows.md)",
        )
    rc, out = run([path, "--version"], None)
    found = re.search(r"\d+\.\d+\.\d+", out.splitlines()[0] if out else "")
    if rc != 0 or not found or found.group() != PINS[name]:
        raise Refused(
            "wrong-version",
            f"{name} reports {found.group() if found else 'no version'},"
            f" the pin is {PINS[name]}",
        )
    return path


def run(argv, root, text=""):
    try:
        proc = subprocess.run(
            argv,
            cwd=root,
            input=text,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )
    except subprocess.TimeoutExpired as e:
        raise Refused("tool-error", f"{argv[0]} timed out after {TIMEOUT}s") from e
    except OSError as e:
        raise Refused("tool-error", f"{argv[0]} could not run: {e}") from e
    return proc.returncode, proc.stdout + proc.stderr


def broke(name, rc, out):
    last = out.strip().splitlines()[-1] if out.strip() else "no output"
    return Refused("tool-error", f"{name} exited {rc}: {last}")


def workflow_files(root):
    folder = Path(root) / WORKFLOWS
    return sorted(
        str(p.relative_to(root))
        for p in folder.glob("*")
        if p.suffix in (".yml", ".yaml") and p.is_file()
    )


def zizmor(root):
    exe = tool("zizmor")
    files = workflow_files(root)
    if not files:
        print(f"tool-gates: no workflow files under {WORKFLOWS}, nothing to check")
        return 0
    rc, out = run(
        [
            exe,
            "--offline",
            "--no-progress",
            "--quiet",
            "--no-config",
            "--no-ignores",
            "--format",
            "json-v1",
            WORKFLOWS,
        ],
        root,
    )
    if rc == 0:
        print(
            f"tool-gates: zizmor {PINS['zizmor']}: {len(files)} workflow file(s), no findings"
        )
        return 0
    if rc not in ZIZMOR_FINDINGS:
        raise broke("zizmor", rc, out)
    try:
        found = json.loads(out)
        hits = [(f, f["locations"][0]) for f in found]
    except (ValueError, TypeError, KeyError, IndexError):
        found = None
    if not found:
        # Output it cannot read drops nothing, so the finding exit stands.
        print(out.rstrip())
        print(f"tool-gates: zizmor refused the workflows (exit {rc})")
        return 1
    records, repo = [], os.environ.get("GITHUB_REPOSITORY")
    if any(f["ident"] == "unpinned-uses" for f, _ in hits):
        # Imported only here: run/weakening.py needs Python 3.11 (tomllib), and the
        # other checks run on whatever python3 the runner's PATH holds. The import
        # would also leave run/__pycache__, which the gate proof reads as a gate.
        sys.dont_write_bytecode = True
        try:
            from weakening import Undecided, covers, load_policy
        except ImportError as e:
            raise Refused(
                "undecided", f"the recorded policy cannot be read: {e}"
            ) from e
        try:
            if not repo:
                raise Undecided("GITHUB_REPOSITORY is unset")
            records = load_policy()
        except Undecided as e:
            raise Refused(
                "undecided", f"an unpinned-uses finding needs a recorded policy: {e}"
            ) from e
    kept = 0
    for f, loc in hits:
        where = loc.get("symbolic", {}).get("key", {}).get("Local", {})
        start = loc.get("concrete", {}).get("location", {}).get("start_point", {})
        at = f"{where.get('verbatim_path', '?')}:{start.get('row', -1) + 1}"
        subject = loc.get("concrete", {}).get("feature", "")
        rec = next(
            (
                r
                for r in records
                if f["ident"] == "unpinned-uses"
                and covers(r, "moving-ref", subject, repo)
            ),
            None,
        )
        if rec:
            print(
                f"tool-gates: unpinned-uses at {at} matches recorded policy {rec['id']}"
            )
            continue
        kept += 1
        print(f"{f['ident']} at {at}: {f.get('desc', '')}: {subject}")
    if kept:
        print(f"tool-gates: zizmor refused the workflows (exit {rc})")
        return 1
    print(
        f"tool-gates: zizmor {PINS['zizmor']}: {len(files)} workflow file(s), every finding matches a recorded policy"
    )
    return 0


def read_as_1_7_12(text):
    """`text` with the job properties 1.7.12 lacks read as one it knows, columns unmoved."""
    return JOB_IDENTITY.sub(lambda m: "job.status".ljust(len(m.group())), text)


def valid_alerts_scope(line, lines):
    """Whether an actionlint output line refuses only a scope GitHub documents, at its level."""
    found = ALERTS_REFUSED.match(line)
    if not found:
        return False
    row, col = int(found[1]) - 1, int(found[2]) - 1
    return row < len(lines) and bool(ALERTS_SCOPE.match(lines[row], col))


def actionlint(root):
    exe = tool("actionlint")
    files = workflow_files(root)
    if not files:
        print(f"tool-gates: no workflow files under {WORKFLOWS}, nothing to check")
        return 0
    refused = False
    for name in files:
        try:
            text = (Path(root) / name).read_bytes().decode()
        except (OSError, UnicodeDecodeError) as e:
            raise Refused("tool-error", f"{name} could not be read: {e}") from e
        rc, out = run(
            [
                exe,
                "-shellcheck=",
                "-pyflakes=",
                "-no-color",
                "-oneline",
                "-config-file",
                str(POLICY / "actionlint.yaml"),
                "-stdin-filename",
                name,
                "-",
            ],
            root,
            read_as_1_7_12(text),
        )
        if rc == 0:
            continue
        if rc != 1:
            raise broke("actionlint", rc, out)
        lines = out.splitlines()
        source = text.split("\n")
        kept = [line for line in lines if not valid_alerts_scope(line, source)]
        # An exit 1 that lists nothing is still a finding.
        if kept or not lines:
            print("\n".join(kept))
            refused = True
    if refused:
        print("tool-gates: actionlint refused the workflows (exit 1)")
        return 1
    print(
        f"tool-gates: actionlint {PINS['actionlint']}: {len(files)} workflow file(s), no findings"
    )
    return 0


def database_files():
    folder = os.environ.get(DB_ENV)
    if not folder:
        raise Refused(
            "missing-database",
            f"{DB_ENV} is not set (refresh steps in docs/reference/tool-rows.md)",
        )
    zips = sorted(Path(folder).rglob("all.zip"))
    if not zips:
        raise Refused("missing-database", f"{folder} holds no all.zip")
    return zips


def database():
    """The number of database files, once the oldest is fresh enough."""
    zips = database_files()
    oldest = min(zips, key=lambda p: p.stat().st_mtime)
    age = (time.time() - oldest.stat().st_mtime) / 86400
    if age > MAX_DB_AGE_DAYS:
        raise Refused(
            "stale-database",
            f"{oldest} is {age:.1f} days old, the limit is {MAX_DB_AGE_DAYS}",
        )
    return len(zips)


def v1_entries(deps):
    """(chain, entry) for each package of a lockfile v1 `dependencies` map, nested ones included."""
    stack = [((), deps)]
    while stack:
        chain, level = stack.pop()
        if not isinstance(level, dict):
            continue
        for name, entry in level.items():
            if isinstance(entry, dict):
                yield (*chain, name), entry
                stack.append(((*chain, name), entry.get("dependencies")))


def undecided_npm_entries(root):
    """Each `lockfile: entry` osv-scanner 2.7.0 would skip as local, or could not be read."""
    found = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in NPM_LOCKS:
            if name not in files:
                continue
            path = Path(folder) / name
            rel = path.relative_to(root)
            try:
                lock = json.loads(path.read_text())
                packages = list(lock.get("packages", {}).items())
                nested = list(v1_entries(lock.get("dependencies")))
            except (OSError, ValueError, AttributeError) as e:
                # A lockfile this cannot read is one the tool may skip, so it is not a pass.
                found.append(f"{rel}: not readable as an npm lockfile ({e})")
                continue
            entries = [(key, e) for key, e in packages if "node_modules/" in key]
            entries += [("dependencies > " + " > ".join(c), e) for c, e in nested]
            found += [
                f"{rel}: {key} has a version and no resolved URL"
                for key, entry in entries
                if isinstance(entry, dict)
                and "version" in entry
                and not entry.get("resolved")
                and not entry.get("link")
            ]
    return found


def lockfiles(root):
    """Each path under `root` whose name osv-scanner would read as package source."""
    found = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d != ".git"]
        found += [
            str((Path(folder) / f).relative_to(root))
            for f in files
            if any(fnmatch.fnmatchcase(f.lower(), p.lower()) for p in PACKAGE_SOURCES)
        ]
    return sorted(found)


def osv(root):
    exe = tool("osv-scanner")
    count = database()
    undecided = undecided_npm_entries(root)
    if undecided:
        raise Refused(
            "undecided",
            f"osv-scanner {PINS['osv-scanner']} would not judge these, so the tree"
            f" would read clean unjudged: {'; '.join(undecided)}",
        )
    # --offline forbids the network; the second flag names the source of the verdict;
    # --config stops the tree under review from supplying the tool's configuration, and
    # --no-ignore stops its .gitignore from hiding a lockfile from the walk.
    rc, out = run(
        [
            exe,
            "scan",
            "source",
            "--config",
            str(POLICY / "osv-scanner.toml"),
            "--offline",
            "--offline-vulnerabilities",
            "--no-ignore",
            "-r",
            ".",
        ],
        root,
    )
    if rc == 0:
        print(
            f"tool-gates: osv-scanner {PINS['osv-scanner']}: no known vulnerabilities ({count} database file(s))"
        )
        return 0
    if rc == OSV_NO_PACKAGES:
        held = lockfiles(root)
        if held:
            raise Refused(
                "undecided",
                f"osv-scanner found no package source in a tree that holds {', '.join(held[:5])}",
            )
        print("tool-gates: no package source in the tree, nothing to check")
        return 0
    if rc == OSV_FINDINGS:
        print(out.rstrip())
        print("tool-gates: osv-scanner refused the tree: known vulnerabilities")
        return 1
    if rc == OSV_ERROR and re.search(r"no offline version|could not load db", out):
        raise Refused(
            "missing-database", "the database lacks an ecosystem this tree uses"
        )
    raise broke("osv-scanner", rc, out)


def osv_stamp(root):
    paths = database_files()
    print(time.strftime("%Y-%m-%d", time.gmtime()))
    for path in paths:
        info = path.stat()
        print(path, info.st_size, int(info.st_mtime))
    return 0


CHECKS = {
    "zizmor": zizmor,
    "actionlint": actionlint,
    "osv": osv,
    "osv-stamp": osv_stamp,
}


def main(argv):
    if not 2 <= len(argv) <= 3 or argv[1] not in CHECKS:
        print(f"Usage: tool-gates.py {'|'.join(CHECKS)} [root]", file=sys.stderr)
        return 2
    try:
        return CHECKS[argv[1]](argv[2] if len(argv) == 3 else ".")
    except Refused as e:
        print(f"tool-gates: refused ({e.kind}): {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
