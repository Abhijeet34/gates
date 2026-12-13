# <picture><source media="(prefers-color-scheme: dark)" srcset=".github/brand/header-dark.svg"><img alt="gates" src=".github/brand/header-light.svg"></picture>

Pre-push git hooks and reusable GitHub workflows that block leaked secrets and hidden AI watermarks.

For developers who want a leaked token stopped before it reaches GitHub.
AI tools can also leave hidden marks, such as zero-width characters in pasted text or provenance records in images, which travel into commits unseen; gates finds them and `clean` removes what it can.
Try it: install [gitleaks](https://github.com/gitleaks/gitleaks), a widely used open-source secret scanner, clone gates at v9, and run the throwaway demo in [Usage](#usage).
It catches accidents, not deliberate bypass: see [Limits](#limits).

A push carrying a GitHub token, refused locally:

```text
9:16PM INF 1 commits scanned.
9:16PM WRN leaks found: 1
gitleaks-pre-push: secrets found in the commits being pushed. Push refused.
gitleaks-pre-push: rotate the credential first - rewriting history does not un-leak it.
error: failed to push some refs to '../demo-remote.git'
```

- **Tokens stop at your machine**: gitleaks' rules plus five for AI-provider keys, such as OpenAI-style `sk-` keys.
- **A push gitleaks did not fully read is refused**, never passed as clean.
- **Cleaning is verified**: `clean` re-reads every file it strips.
- **CI repeats both scans** on every pull request, covering pushes that bypassed the hook.

## Requirements

`git`, `bash` and gitleaks on `PATH`; the hook refuses every push without it.
On macOS, `brew install gitleaks`; on Linux, the release binary from [gitleaks releases](https://github.com/gitleaks/gitleaks/releases), which is what CI installs.
The watermark scan also needs Python 3 and, for images and PDFs, `exiftool`.
Tested with gitleaks 8.30.1, the version CI installs, and Python 3.15 on macOS; CI runs on Ubuntu 24.04.

## Install

Protect one repository first; this changes nothing outside that clone.

```sh
git clone --branch v9 https://github.com/Abhijeet34/gates.git
cd gates
.ci/gitleaks/sync.sh path/to/your-repo
```

`sync.sh` writes four files into the repository (`.gitleaks.toml` and three hooks in `.githooks/`) and sets that clone's `core.hooksPath` to `.githooks`.
Commit the four files so CI checks the same copies.
Syncing replaces the repository's existing hooks setup: Husky or any other `core.hooksPath` hooks stop running (see [Limits](#limits)).
v9 is the latest release today; [Releases](https://github.com/Abhijeet34/gates/releases) lists any newer one.

What runs on its own once synced:

- `pre-push` scans the commits you push, then runs the repository's existing `.git/hooks/pre-push` if it has one.
- `commit-msg` refuses a `Co-authored-by:` or "Generated with" line that credits an AI tool.
- `pre-commit` acts only when commits are signed with a hardware security key and none is plugged in.

To turn all three off: `git -C path/to/your-repo config --unset core.hooksPath`.

## Usage

### See a token refused

Run this in the folder that holds `gates`; it builds a throwaway repository and a local remote, so nothing leaves the machine.
The token is random characters in the shape of a GitHub token, not a real one.

```sh
cd gates
git init -q ../demo && git init -q --bare ../demo-remote.git
.ci/gitleaks/sync.sh ../demo
cd ../demo && git remote add origin ../demo-remote.git
printf 'TOKEN = "ghp_%s"\n' "$(LC_ALL=C tr -dc A-Za-z0-9 </dev/urandom | head -c 36)" > config.py
git add -A && git commit -qm "feat: add config"
git push origin HEAD
```

```text
synced ../demo/.gitleaks.toml
synced ../demo/.githooks/pre-push
synced ../demo/.githooks/commit-msg
synced ../demo/.githooks/pre-commit
9:16PM INF Unknown SCM platform. Use --platform to include links in findings. host=
9:16PM INF 1 commits scanned.
9:16PM INF scanned ~29709 bytes (29.71 KB) in 33.3ms
9:16PM WRN leaks found: 1
gitleaks-pre-push: secrets found in the commits being pushed. Push refused.
gitleaks-pre-push: rotate the credential first - rewriting history does not un-leak it.
error: failed to push some refs to '../demo-remote.git'
```

The remote holds no commit afterwards.

### Find the line that leaked

The refusal counts leaks but does not name them; gitleaks does, with the value hidden:

```sh
gitleaks git --verbose --redact --no-banner --no-color .
```

```text
RuleID:      github-pat
File:        config.py
Line:        1
Commit:      6c64c92b03f59c3e47725b8f8a32164ef275dd19
```

### Check a file for hidden characters

Run this from the folder that holds `gates`.
`inspect` changes nothing; `clean` edits only the files you name.

```sh
cd gates
python3 -c 'print("Fixed the parser.\u200b It handles tabs now.")' > ../notes.md
python3 system-maintenance/git-hooks/watermark-scan.py inspect ../notes.md
python3 system-maintenance/git-hooks/watermark-scan.py clean ../notes.md
```

```text
watermark-scan: findings in ../notes.md
  text.zero-width              clearable   zero-width space [U+200B] line 1
watermark-scan: CLEANED and VERIFIED  ../notes.md - removed 1 finding(s), re-read shows none
```

`clean` keeps the original beside the file as `notes.md.orig`.

### Protect every repository on this machine

**This changes git's global configuration**: it copies the hooks to `~/.git-hooks` and points the global `core.hooksPath` there, so they run in every repository that does not set its own.

```sh
cd gates
system-maintenance/git-hooks/install.sh deploy
system-maintenance/git-hooks/install.sh check
```

It is tuned to its maintainer's machine, so read [Limits](#limits) before running it.
To undo it: `git config --global --unset core.hooksPath`.

## Using it in CI

Add a workflow to the repository you synced, pinned to one gates commit (a full commit hash, so a moved tag cannot change what runs):

```yaml
name: gates
on: [pull_request]
permissions:
  contents: read
jobs:
  secret-scan:
    uses: Abhijeet34/gates/.github/workflows/shared-secret-scan.yml@2d148ff3bdbc336b2c8b81842fb7709b9116080c # v9
  watermark-scan:
    uses: Abhijeet34/gates/.github/workflows/shared-watermark-scan.yml@2d148ff3bdbc336b2c8b81842fb7709b9116080c # v9
```

Get the commit for a release with `gh api repos/Abhijeet34/gates/commits/v9 --jq .sha`.
The secret scan fails when your synced files differ from that release's, so sync from the same release you pin, and re-run `sync.sh` when you move the pin.

## Limits

- **A hook is an accident-catcher, not a control.** `git push --no-verify` skips it; only the CI scan sees what that let through.
- **A refused push does not un-leak anything already pushed.** Rotate the credential.
- **The hook cannot read a token inside a binary file or one added while resolving a merge**; the CI scan, which also reads the checked-out files, can.
- **The secret scan finds tokens by pattern.** A password with no recognisable shape gets through.
- **The machine-wide install enforces its maintainer's rules everywhere.** The secret scan covers only `github.com/Abhijeet34/*` until you add your own globs to `~/.git-hooks/pre-push-allow`; pushes are refused when a commit's author email is not a GitHub noreply address and the remote is public or unknown; unsigned commits pushed to `main` are refused.
- **Syncing replaces the repository's other hooks.** Husky or any other `core.hooksPath` setup, and `.git/hooks` scripts other than `pre-push`, stop running.
- **Watermarks drawn into an image's pixels**, such as Google's SynthID, cannot be removed; `clean` reports them as `UNVERIFIED`.
- Windows is untested.

## Documentation

- [Add the scans to another repository's CI, pin them and update the pin](docs/reference/shared-workflows.md)
- [What each machine-wide hook checks, and why it is built that way](system-maintenance/git-hooks/README.md)
- [What the watermark scan detects and how `clean` decides a file is clean](system-maintenance/git-hooks/README.md#the-no-watermarking-gate)
- [Which file holds which check](docs/reference/repository-map.md), including the code-review and merge checks this repository also ships
- [Run this repository's own tests before sending a change](docs/how-to/run-the-checks.md)

## Contributing, security and support

- [CONTRIBUTING.md](CONTRIBUTING.md) says how to propose a change, and [AGENTS.md](AGENTS.md) holds this project's build and check rules.
- [SECURITY.md](SECURITY.md) gives the private route for reporting a vulnerability; never open a public issue for one.
- [SUPPORT.md](SUPPORT.md) says where a bug report, a feature request or a question goes, and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) applies in every project space.

## Licence

Licensed under the Apache License 2.0; see [LICENSE](LICENSE) and [NOTICE](NOTICE).
