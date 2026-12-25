# Machine-wide git hooks

The seven hooks git runs from `~/.git-hooks`, tracked here so the machine can be rebuilt from the repository, plus the four gates one of them runs.

`install.sh deploy` writes them out; `install.sh check` reports drift and never absorbs it.

## Why the secret scan moved up here

`.githooks/pre-push` at the repository root is the canonical gitleaks gate, and `.ci/gitleaks/sync.sh` copies it to every sibling repository.
It is armed by `git config core.hooksPath .githooks`, which is repository config and not a tracked file, so no commit can turn it on and **a fresh clone starts inert**.
That was measured on 2026-08-17: a `--depth 1` clone of a repository that ships its own hook carries `.githooks/pre-push` in its tree and reports an empty `core.hooksPath`, so the gate is present and does nothing.

Machine-wide is the only level at which a clone is covered the moment it exists, because global config applies to every repository that has not overridden it - including every clone that does not exist yet.

## What it does and does not execute

The dispatcher never runs a script that arrived with the repository being pushed.

Git deliberately does not populate `.git/hooks` from a clone, precisely so that cloning hostile code cannot execute it.
A global hook that chained into `"$toplevel/.githooks/pre-push"` would hand that property straight back, and third-party clones do live on this machine - a clone of `gitlab.gnome.org/GNOME/meld` is one.

So the scanner is always `~/.git-hooks/gitleaks-pre-push`, a byte copy of `.githooks/pre-push` deployed from this repository, and the rules are always `~/.git-hooks/gitleaks.toml`, a byte copy of `.gitleaks.toml`.
Nothing out of a pushed repository is executed or read as configuration, allowlisted or not.
`test-global-hooks.sh` proves it with a throwaway repository whose own `.githooks/pre-push` writes a marker file: the marker must not exist, both before and after that repository is allowlisted.

## The repository's own extension: `.githooks/pre-push.local`

A caller cannot edit its `.githooks/pre-push`, because `shared-secret-scan.yml` compares it byte for byte with gates' copy at the locked commit and `.ci/gitleaks/sync.sh` overwrites it.
So the canonical hook runs one repository-owned extension: an executable, git-tracked `.githooks/pre-push.local`, given the hook's own arguments and the buffered ref list on stdin.
It runs last, only after the secret scan and the chained hook - the watermark, exposure and signature gates on a machine with these hooks deployed - have passed, and its exit status is the push's.
With no such file the hook behaves exactly as it did before.
An untracked, non-executable or symlinked `pre-push.local` refuses the push without running, because a symlink's target is code git does not track.

This does not reopen the hazard above.
The extension runs only when the hook executing is the repository's own `.githooks/pre-push`, armed by that repository's `core.hooksPath`, which is already code out of that repository run by the person who armed it.
The deployed `~/.git-hooks/gitleaks-pre-push` is the same bytes but lives outside the repository, so it never runs `pre-push.local`; `test-global-hooks.sh` pins that with an allowlisted repository whose `pre-push.local` writes a marker.

## The allowlist

The allowlist is therefore about blast radius, not about code execution.
A repository not on it is left completely alone - not scanned, not refused, and on the same code path it had before this hook grew a scan.

Entries are matched as shell globs against the normalised identity of the repository's `origin` remote: host, owner and name, with the scheme, any userinfo, any port and any trailing `.git` removed.
The built-in entry is `github.com/Abhijeet34/*`.

Normalising that URL is where a sloppy parser becomes a spoof, so the userinfo strip only fires on an `@` that lies before the first `/` - the authority, not the path.
A `${url#*@}` applied to the whole string normalises `https://evil.example/x@github.com/Abhijeet34/y` to `github.com/Abhijeet34/y`, which matches.
That URL, four more shapes like it, and the six that must still match - including a credential-bearing origin such as `https://user:pass@github.com/Abhijeet34/automation.git`, where the colon inside the userinfo must not be mistaken for the host:port separator - are pinned in `test-global-hooks.sh`; reintroducing the whole-string strip fails exactly that one case and nothing else.

Keyed on `origin` rather than on a physical path because a clone chooses its own path, and a path list would need a new line for every clone - which is the per-repo setup this hook exists to remove.
Keyed on the owner rather than a list of names because a new repository of his should be gated the day it is created, and the failure mode of a name missing from a list is silence.
`case` anchors the pattern at both ends, so `github.com.evil.example/Abhijeet34/x` does not match.

`origin` is also the right key for a push to a local bare, a mirror or a staging remote: that work is on its way to `origin`, so keying on the push target would leave it unscanned.

`~/.git-hooks/pre-push-allow` extends the list, one glob per line, `#` comments allowed.
It can only ever cause more repositories to be scanned, never fewer.

### `core.hooksPath` swallows the other hooks, so `commit-msg` and `pre-commit` are synced

`core.hooksPath` replaces the hooks directory outright, so a repository pointed at its own `.githooks` runs **no** global `commit-msg`, `post-checkout`, `post-commit` or `post-merge`.
Measured 2026-08-17 with a global `commit-msg` that prints a marker: it fires before the repository sets `core.hooksPath=.githooks` and does not fire after.
The cost was the agent-attribution refusal in `commit-msg` (any vendor's `Co-authored-by:` or `Generated with/by` line; `test-commit-msg.sh` pins it) and nothing for git-lfs, because none of the gated clones had an LFS-tracked file.

`.ci/gitleaks/sync.sh` now installs this directory's `commit-msg` as `.githooks/commit-msg` beside `pre-push`, with the same comparison in `shared-secret-scan.yml` and the same `--check` drift report (missing, edited, not executable).
A clone synced before that change shows `DRIFT ... .githooks/commit-msg: missing` until `sync.sh <clone>` is re-run.
`post-checkout`, `post-commit` and `post-merge` are still swallowed; no gated clone uses them.
`pre-commit` was swallowed too, so the YubiKey notice below did not reach those clones; `sync.sh` now installs it as `.githooks/pre-commit` the same way, with the same comparison and drift report.
A repository extends it with a tracked, executable `.githooks/pre-commit.local`, which runs only after the notice has passed and only from the repository's own copy, under the same rules as `pre-push.local` below.
A clone synced before that change shows `DRIFT ... .githooks/pre-commit: missing` until `sync.sh <clone>` is re-run.

## The YubiKey notice: `pre-commit`

A commit signed with an `sk-` key while no YubiKey is plugged in used to fail only after the message was written, with `Couldn't sign message: device not found?` and `fatal: failed to write commit object`.
`pre-commit` runs before the message editor and refuses it with one line instead:

```text
YubiKey needed: plug in YubiKey 1 or YubiKey 2 and commit again.
```

It acts only when signing will need the key: `commit.gpgsign` on, `gpg.format` ssh, a committer that is not a `[bot]`, and a signing key whose `.pub` (or `key::` literal) has an `sk-` type, or no `user.signingkey` with `gpg.ssh.defaultKeyCommand` set.
Any Yubico device on the USB bus (vendor id 0x1050) counts as present, because YubiKey 2 is a full fallback for YubiKey 1.
The probe is `ioreg -p IOUSB -l -w0`: it lists devices without opening one, so it never asks for a touch, and a private key is never read.
`GATES_YUBIKEY_PROBE` replaces that listing, which is how `test-pre-commit.sh` feeds it one device list per case.

Covered: `git commit`, `git commit --amend`, and the reword and edit stops of `git rebase -i`.
Not covered, because git runs no `pre-commit` for them: rebase picks, cherry-pick, revert, merge commits, `git tag -s` (git has no pre-tag hook) and `--no-verify`; those still end in git's own error.
A hook cannot see the command line, so `--no-gpg-sign` is refused while the key is out; `git -c commit.gpgsign=false commit` is the form it reads.

## The no-watermarking gate

`watermark-scan.py` refuses a push carrying **detective provenance**: a signal whose function is to let a machine classify the artefact as machine-made.
The rule is the owner's, in `~/OPINIONS.md` under "Provenance is for readers, never for machine detection", and its scope is every type of file and data, code included.
The test is purpose, not medium.

**Attributive provenance is never flagged** - a cited source, a measured claim, an authorship line, a `Decided by:` record, a commit trailer, an EXIF `Software` naming the editor a human drove.
`Software: Preview.app` is a tool record for a reader; `softwareAgent: gpt-image` is a machine-detection signal, and only the second is a finding.

What it detects, in two witnesses that back each other up:

| Where | What |
|---|---|
| text | invisible and steganographic codepoints: zero-width marks, bidi overlays and isolates, word joiner and invisible operators, soft hyphen, variation selectors, Mongolian and Hangul blanks, reserved-ignorables, noncharacters, and the Unicode Tags block U+E0000-E007F |
| binaries, raw bytes | C2PA/JUMBF manifest labels, `c2pa.watermarked*`, `c2pa.soft-binding`, the IPTC algorithmic `digitalSourceType` values, and a bare `SynthID` marker |
| binaries, exiftool | JUMBF groups, `digitalSourceType`, EXIF `Software`, XMP `CreatorTool`/`XMPToolkit`, `softwareAgent`, PDF `Producer`/`Creator` and the PDF XMP packet, and PNG `tEXt`/`iTXt`/`zTXt` generator chunks |
| binaries, exiftool warnings | a warning naming a structural parse failure - `Error reading xref table`, `Truncated`, `Corrupted` - because a container the inspector could not read was never established clean. `[minor]` warnings, which are ordinary tag-level noise, are not findings |
| containers | zip-family members (docx, xlsx, pptx, odt, epub, jar), PDF stream payloads raw and inflated, base64 `data:` URIs in text, and whole images carried inside another binary such as an ICO's payload - breadth-first, one level per pass, to a depth cap |
| names and messages | every path in the pushed ranges - filenames, directory names and submodule gitlink names - and every commit message, through the same codepoint engine |
| any text-like blob | a blob no decoder read in full. One non-UTF-8 byte used to route the whole file to the byte-marker scan, which knows no codepoints, and the file then reported `clean` |

Detection has three tiers, and which one a finding lands in decides what `clean` may claim about it:

| Tier | Meaning | What `clean` does |
|---|---|---|
| blocking, clearable | the mark is in the metadata or the bytes | strips it, then re-reads to prove it |
| blocking, UNCLEARABLE | the mark is in the PIXELS - a `c2pa.watermarked` assertion, or a generator known to mark undeclared (the Google SynthID family: Imagen, Veo, Gemini image output, Lyria, Nano Banana) | strips every removable signal and re-verifies it, then reports `UNVERIFIED`, names the generator, and lists every remedy |
| advisory | a producing tool, attributive by default | nothing. It is printed as `NOTED` and left for a human |

A GENERIC AI-generated marker from a generator that is on no known-pixel-watermarking list stays **clearable**, which is what this gate has always done.
Whether it should is an owner decision, registered as `provenance-gate-audit-v7-decision-generic-ai-marker-posture`; `GENERIC_AI_MARKER_UNCLEARABLE` in the scanner is the whole of the change when the answer arrives, and nothing else in the file encodes that posture.

### A tool tag is examined and NOTED, never refused on its own

A container recording the tool that produced it is attributive by default.
`Producer: appifact kit` names a publishing tool the way Word or Acrobat does, and refusing on the bare tag would break every PDF in the tree.
But skipping it is worse, and skipping it is what this gate used to do: PDF `Producer` was in no field list, so a PDF carrying one was handed to exiftool and then reported `clean` without the tag ever being read.
That is the same empty green the gate exists to prevent.

So a generator field whose value names no known generative pipeline is `binary.tool-tag`: printed as a `NOTED` line naming the field and its value, counted in the summary, exit status untouched, and left for `watermark-allow.conf` or a human to judge.
`clean` never strips one - attributive provenance is kept in full.
A value that DOES name a generative pipeline is `binary.generator-tool` and refuses, in a PDF exactly as in a PNG; the classification is one taxonomy across every container.
`clean` therefore means "examined and nothing found", where it used to mean "examined for everything except this".

The byte scan runs on binary blobs only, deliberately.
Source code legitimately names every one of those strings - `watermark-scan.py` itself does - and a detector that flags its own rules is the same defect as a filename-safety detector flagged for containing the RLO codepoint it exists to catch.

### Opposite default to the secret scan, and why

The gitleaks gate is opt-IN: it asks whether a push leaks *our* secrets, which is meaningless in a third-party clone.
This gate is opt-OUT: it asks whether *we* are shipping a machine-detectable origin mark, and every push from this machine is us shipping - including from a repository that does not exist yet, which no allowlist can name in advance.
Sharing one switch would have made every new project born ungated, which is the failure this file's own "machine-wide is the only level at which a clone is covered the moment it exists" argument exists to prevent.

`watermark-optout.conf` is that opt-out list, one origin-identity glob per line, and **an entry with no written reason is refused rather than honoured** - the value of an opt-out list is that nobody can widen it silently.
It is seeded only with upstreams this machine reads rather than authors: GNOME, zsh-users, zdharma-continuum, RustSec, sineto.
A repository of ours never belongs there.

### Two exemptions, and the difference between them

**Structural**, in the scanner, for contexts that are legitimate wherever they occur - because a path list cannot cover a file nobody has written yet:

- a variation selector after an emoji base or a keycap digit is emoji presentation, not a channel. The base test is `unicodedata.category` in `So`/`Sk`, plus a short explicit list of Emoji=Yes characters Unicode does not categorise as symbols. That list is load-bearing: U+2139 INFORMATION SOURCE, which fleet tooling wrote as an emoji (measured 2026-08-31), has category `Ll`, the same as the letter `a`, whose variation selector must still be a finding.
- ZWJ inside an emoji sequence, and ZWJ/ZWNJ between Arabic-script or Indic letters, are spelling. The same codepoints in English prose are still findings.

**`watermark-allow.conf`**, for a decision, and every entry must name its reason after `#` or the scanner refuses to load it:

- a `text` entry lists the exact codepoints it excuses, so widening a file's character set is a new finding rather than a silent inheritance.
- a `blob` entry is keyed on the object's **content**, so a regenerated or edited asset is refused again under its new sha - which is what stops a replacement inheriting the exception it was meant to end.

Two entries today.
automation's `80-archives-files.zsh` holds bidi and zero-width codepoints in the character class its own filename-safety check matches against.
papertrace's evasion suite and canonicaliser hold the attack corpus a Unicode canonicaliser is defined by, bounded to the invisible set it normalises - the Tags block, the noncharacters and the reserved-ignorables are deliberately not excused there.

### The banner, and why replacing it was the only remedy

`firstmate/assets/banner.png` was the third entry, and it is the worked case for an UNCLEARABLE finding.
Blob `f81282ea33287428b787fe2a2d1d01bb7185970c`, inherited from upstream, carried a C2PA manifest signed by OpenAI OpCo, LLC through the SSL.com C2PA CA chain: `softwareAgent: gpt-image v2.0`, `claim_generator_info: OpenAI Media Service API`, `digitalSourceType: trainedAlgorithmicMedia`, and a **`c2pa.watermarked.unbound`** assertion - a watermark carried in the pixels rather than in the metadata.

Stripping the manifest would have made the file **read** clean while the mark remained, which converts a visible finding into a false pass, so the only honest remedy was to replace the image - a call about the project's front page, and the owner's.
He answered it on 2026-09-01: `assets/banner.png` is blob `9b87c88da0b480c94f23f8804f7e60f2dd7fb842` now, 533,574 bytes, and `watermark-scan.py inspect` reports it clean, so the entry was removed rather than left excusing a file that passes on its own.
`test-watermark-scan.py` pins that dead sha out of the shipped allowlist, because a content-keyed exemption outlives its content silently - the sha stops matching anything and nothing says so.

## inspect, clean, verify

The gate detects; the remedy is a separate verb the author runs, and the two share one engine.

```bash
watermark-scan.py inspect <path>...            # every finding, tagged clearable or UNCLEARABLE
watermark-scan.py clean [--out DIR] <path>...  # remove what is removable, then re-read to prove it
watermark-scan.py verify <path>...             # re-read and assert the artefact is clean
```

A push hook deliberately does **not** clean.
Mutating what you are pushing means rewriting commits behind you, which is worse than the finding; the refusal names `clean` instead, and you commit and push again.

`clean` never writes in place without leaving the original alongside as `<path>.orig`, and refuses rather than overwriting an `.orig` that already exists.
`--out DIR` writes the cleaned copy elsewhere and leaves the input untouched.
It honours `watermark-allow.conf`, matched on the repository-relative path and on content rather than on origin - so `clean` over this repository leaves the filename detector's character class byte-identical instead of deleting the codepoints it exists to match.

The verdict comes from **re-reading the artefact**, never from the exit status of the tool asked to change it.
This is structural rather than a convention: `clean_verdict` is the only place a clean verdict is produced, it takes the re-detection's findings as an argument, and no code path reaches `cleaned` without passing through it.
The strip tool's exit status is not one of its arguments and must not become one.

Four outcomes, and there is no fifth:

| Verdict | Meaning |
|---|---|
| `CLEANED and VERIFIED` | stripped, re-read with the full engine, nothing found |
| `NOT CLEAN` | a signal the gate CAN see is still there after the strip |
| `UNVERIFIED` | every removable signal is gone and re-verified, and a class nothing local can measure remains. Neither "clean" nor "marked" |
| `UNSCANNABLE` | nothing established the file either way - it did not decode, or the container did not parse |

That last row is the whole reason the encoding refusal exists one layer up, and it is why an unclearable class surfaced only by the RE-READ now blocks.
It did not before: the unclearable set was taken from the pre-strip scan while unclearable findings were filtered out of the residual, so that input reached neither test and printed `CLEANED and VERIFIED`.
No file on this machine is known to produce it, which is the point - a code path that can emit a clean verdict without a successful re-detection is a defect before anything reaches it.

A SECOND witness runs alongside the re-read, because a container that rewrites metadata by appending rather than by replacing defeats the first: a PDF incremental update leaves the old object in the file, where exiftool reports the tag gone and a byte scan does not.
Measured 2026-08-31 on a PDF whose `Producer` was `Midjourney v6`: `exiftool -all= -overwrite_original` warns "PDF edits are reversible", then reports `Producer` gone while the string is still in the bytes.
`clean` runs that witness for every generator value it removed and reports `NOT CLEAN` naming the surviving value.

### Attributive provenance survives the strip

A bare `exiftool -all=` is a correct strip and a wrong outcome: it wiped `Artist`, `Copyright` and `XMP-dc:Rights` off an asset alongside the Midjourney tag, which is the standing rule in `~/OPINIONS.md` inverted.
One exact-match table, `ATTRIBUTIVE_FIELDS`, is read at both ends - detection never flags one of those fields carrying a human value, and `clean` copies exactly those back after the strip with exiftool's own `-tagsFromFile @`.

The test is the VALUE, never the field's name.
`Artist: Midjourney` is detective wearing an attributive field's name: it is a finding, it is stripped, and it is not restored.
It was detected by nothing at all before this - `Artist` was in no field list.

### Which formats `clean` can write

| Format | Writer | Fidelity witness, measured |
|---|---|---|
| md and other text | codepoint removal in place | byte-exact minus the flagged codepoints |
| png, jpg, gif, webp, avif, heic, mp4, mov | `exiftool -all=` plus the attributive copy-back | pixel and frame signatures identical |
| pdf | exiftool, then a `qpdf` rebuild so the superseded object is gone | content stream intact, `Author` kept |
| tiff | ImageMagick `-strip`, then the attributive copy-back | pixel signature identical |
| mp3, wav, mkv, webm, flac, ogg, opus, aiff, avi | `ffmpeg -map_metadata -1 -c copy`, which re-encodes nothing | PCM and raw-video hashes identical, `Artist` and `Copyright` kept |
| svg | XML-level removal of `<metadata>`, XMP packets and RDF blocks | the drawing intact |
| zip-family (docx, odt, …) | repack with every media member cleaned by the writers above | every member present, document body unchanged |

exiftool cannot write mp3, wav, mkv or svg at all, and cannot delete `IFD0` from a TIFF - it answers `[minor] Can't delete IFD0 from TIFF` and leaves the value in the bytes whether it writes in place or to a new file.
`mp4`, `m4a` and `mov` deliberately stay on exiftool: it writes those today with frame signatures identical, and swapping a working writer for another buys nothing.
A writer whose tool is absent **refuses by name** and never falls through to one that cannot reach the value, because a `clean` that removed nothing must not look like one that removed everything.

An allowlisted finding is still a finding, so neither verb calls such a path clean.
`inspect` closes with `N allowed, 0 blocking` and `verify` with `VERIFIED - N allowed, 0 blocking`, above the `ALLOWED` lines naming each excused finding and its reason; the word `clean` is reserved for a path where nothing was found at all.
A noted tool tag reads the same way, as `N noted, 0 blocking`, and the two counts combine.
Exit status is untouched by this - an excused finding never blocked a push and still does not.

### Clearable and unclearable, which is the whole of it

The line is drawn by whether removal is **verifiable on a re-read**.
Invisible codepoints and container metadata are either in the bytes afterwards or they are not; measured 2026-08-31 on the firstmate banner, `exiftool -all= -overwrite_original` takes the whole signed manifest out - zero JUMBF tags and zero `c2pa` byte markers afterwards, 3,011,594 bytes down to 2,982,495.

An unbound watermark is not like that.
It lives in the pixels, so removing the assertion that declares it removes the declaration and not the mark.
`clean` therefore strips what it can, re-reads to prove it, and reports **`UNVERIFIED`** - not `clean`, and not `marked` either, because nothing here read the pixels in either direction.

**The remedy is every remedy, not one.**
This used to end at "the asset must be REPLACED", and that was wrong in a way worth naming so it is not rebuilt: it assumes a replacement EXISTS.
When the artefact is precisely the thing wanted - a generated image or video that IS the work - "replace it" is a refusal wearing a remedy's clothes, and it takes a decision belonging to the author and makes it inside a tool.
Corrected on the owner's instruction, 2026-09-02.

So the output states what was found and names the generator, what was removed and re-verified, what could not be established, and then every path that exists: re-synthesise the pixels through a generator that does not mark using this asset as input; recreate as vector where it is a logo, icon, banner or diagram; re-encode or transform, flagged honestly as best-effort and unverifiable; replace it where a replacement exists; or use it as it is, which is the author's call and stays visible rather than being refused on their behalf.
No re-synthesis pipeline is implemented here and none is planned in this change, so remedy 1 is named as a step you run elsewhere.

The rule that does not bend is the other half: a best-effort transform earns `UNVERIFIED`, never `clean`.
Shipping an unverified asset with your eyes open is legitimate; being told it is clean when nothing established that is not.

There are two ways into that class, and the second is the one a declaration-only test misses.
A `c2pa.watermarked.*` assertion DECLARES the mark, and that is the banner case below.
A generator on the known-pixel-watermarking list declares nothing a strip can remove - Google's SynthID family embeds in the pixels and its metadata footprint is IPTC `digitalSourceType` plus credit text - so keying only on the declaration let `clean` print `CLEANED and VERIFIED` over a file a vendor detector would still flag.
Its notice is worded for that evidence rather than borrowing the manifest one, because there is no manifest here, and it names the generator: the remedy for this class is to stop using the tool that produced the asset, which is what `~/OPINIONS.md` already says about a generator that marks what it produces.

Three ceilings, stated rather than left as silent gaps, because "strip all and any" has a boundary and claiming past it is worse than not scanning at all.

A statistical or token-sampling text watermark - SynthID text among them - leaves no codepoint and no metadata, so nothing here detects it and nothing here claims to remove it.
There is no local detector for one and this gate will not pretend otherwise; paraphrase-to-humanize is deliberately not implemented, because it cannot be verified and it degrades the writing.
The remedy is the tool-choice half of `~/OPINIONS.md`: do not use a service known to sample-watermark its output.

A pixel-domain mark cannot be removed here at all, only refused.
Where the generator is identifiable the refusal names it, which is the only actionable remedy that class has.
Where it is not - an undeclared mark from a generator on no list - nothing here sees it, and that is the honest floor of the detection half.

And `verify` answers "is anything detectable left in this file", never "was this file ever marked" - a copy of the banner whose manifest has been stripped verifies clean and is not.
`clean`'s own report, or `inspect` on the original, is what answers that.

### Cost, measured 2026-08-31 and re-measured 2026-09-02

| Shape | Time |
|---|---|
| ordinary incremental push, 5 commits (`meld`, forced in scope) | 0.15-0.25s; 0.240s after |
| opted-out repository, fast path | 0.07-0.10s |
| worst case: first push of a whole history to a remote holding none of it - `meld`, 5,842 commits, 21MB clone | 26.8s and 29.8s over two runs; 27.5s and 27.4s after container recursion; 33.8s after the base64 closures |

The worst case is the same class as the gitleaks gate's own full-history scan, and it is not what an ordinary push pays.
Container recursion, the largest addition, cost 2.4% of it: the walk only descends a blob that actually is a container, and the diff pass that gives every path per blob is 0.18s over meld's whole history.
The base64 closures cost the rest, and that number is a deliberate trade rather than an oversight: scanning every text blob for base64 fragments is 7.0s over meld's 289MB of text, and the pre-filter that would reclaim it - only look at a blob with a 128-character line - is measured at 0.54s but skips a base64 payload wrapped at PEM's 64 columns, which is a real shape.
False negatives outrank cost in the owner's own ranking, and the number that decides whether anyone reaches for `--no-verify` is the ORDINARY push, which pays 60 to 90 milliseconds more.
The false-positive delta over the same corpus was measured against the pre-change scanner rather than argued: unchanged on our own repositories, and `meld` 123 to 165 - all 42 of meld's new ones are the encoding refusal firing on latin-1 `po/ChangeLog` entries, in a clone already on the opt-out list.
That measurement also surfaced 48 findings in meld's `po/*.po` gettext catalogues - Hebrew and Persian bidi marks, a Slovenian RLE, German BOMs - which are legitimate right-to-left typesetting and one concrete reason a third-party upstream belongs in the opt-out.
None of our own repositories carries a translation catalogue today; the first that does will need either a structural RTL exemption or an allowlist entry, decided on that repository's evidence rather than pre-built here.

### The CI backstop

`.github/workflows/shared-watermark-scan.yml` scans the tree in CI, beside `shared-secret-scan.yml` and for the same reason: the hook is the gate, and this is what sees what the hook never did.
Four things bypass the hook, all measured or structural - `git push --no-verify`, a machine with no deployed hook, any commit made on GitHub itself (web edit, API, Actions), and the filed fail-open in the repo-local chain when the global hook is absent.

Its scope is the **tree**, not history, which is the one place it differs from the secret scan beside it.
A credential committed and later deleted is still published, so that scan must read every commit; a watermark deleted at HEAD is genuinely gone from the artefact anyone downloads.

It refuses rather than passing whenever it cannot establish a verdict: a caller not carrying the scanner, a missing allowlist, a checkout git lists no file in, or a scanner that exits 0 having printed nothing.
`.ci/test-watermark-scan-workflow.sh` runs the scan body, `run/watermark-scan.sh`, under `bash -e`, the way the runner runs it, and that is what caught a `grep -c` matching nothing aborting the whole step on the assignment - so the case the count exists to catch refused with no message at all.

## The exposure gate

`exposure-scan.py` refuses a push that publishes who made it or the machine it was made on.
It runs on every push, with no allowlist and no opt-out: a leak of this machine's identifiers is the same leak from a third-party clone as from one of ours.

| Check | What it reads | Refused toward |
|---|---|---|
| `identity.author`, `.committer`, `.tagger`, `.co-authored-by`, `.signed-off-by` | every commit and annotated tag object in the pushed range, and every trailer line in their messages | public or unverifiable |
| `machine.home-path`, `.hostname`, `.mac-address`, `.hardware-id` | every added line, every path, and every commit and tag header and message | public or unverifiable |
| `content.vulnerability-count` | the same text, for a count carrying a security source or noun (`Dependabot alerts`, `code scanning alerts`, `vulnerabilities`, `CVEs`) | public or unverifiable only |

An identity passes only if it matches `ALLOWED_IDENTITIES` in the scanner: GitHub's `*@users.noreply.github.com` form, which covers Dependabot and `github-actions[bot]`, `noreply@github.com` for web-flow merges, `support@github.com`, which is Dependabot's own `Signed-off-by`, and `noreply@anthropic.com`.
That set was drawn from every author, committer, tagger and trailer address in the local clones' history since 2026-06-01, measured 2026-09-17; every other address found there was a personal one or a company domain naming a person.

### Why a gate, and not only a config fix

Commits carrying a personal address reached public repositories in September 2026 while the global `user.email` was the noreply address, no clone set a local one, and no environment variable set one.
The commits that did so carry good SSH signatures from the global signing configuration, so the global config was read when they were made; the address came from something overriding it for that one invocation.
What did the overriding was not identified.
The gate is what makes the cause not matter: whatever writes the address next, the push that would publish it is refused.

### Needles are derived, never written down

A hook that shipped a list of this machine's identifiers would publish exactly what it hides, so every value is read at run time and none appears in this repository, its tests included.

| Platform | Source |
|---|---|
| any | `$HOME` and the password-database home, so a sandbox with a throwaway `HOME` still catches the real one; `uname -n` |
| macOS | `scutil --get LocalHostName` and `HostName`; `ether` lines from `ifconfig`; `IOPlatformSerialNumber` and `IOPlatformUUID` from `ioreg` |
| Linux | `/sys/class/net/*/address`; `/etc/machine-id` |

Derivation runs only once a push is known to introduce commits; a delete-only push, which has nothing to scan, lands even on a machine that cannot derive its own identifiers.
Once derivation runs, a missing `scutil`, `ifconfig` or `ioreg` on macOS, or a failing one, is a refusal naming the tool: dropping a class would pass the exact push it exists to stop.
The dispatcher appends `/usr/sbin:/sbin` to `PATH` for them, because a stripped `PATH` lacks both.
A MAC address matches in any spelling - colons, hyphens, dots, or none - and a value too short to be distinctive (a home under 6 characters, a hostname under 4, `localhost`) is not used.

The refusal never repeats what it found: a machine value is named by class and location only, a path containing one is redacted, and an address is masked to its first character and domain.
A pipeline push returns the hook's stderr into step output, and a refusal that quoted the value would publish it there.

### Public, private, and unverifiable

The destination is the URL git passes as `$2`.
A local destination, such as a mirror or staging bare, is judged by `origin` instead, because that is where its work is headed; a repository with no network origin publishes nothing and counts as private.
A `github.com` repository is asked `gh api repos/<owner>/<name> --jq .visibility`, and only `private` or `internal` makes it private.
Any other answer, a failed lookup, and every other host are **unverifiable**, and refuse exactly as public does.
The lookup only runs when there is a finding, so a clean push pays nothing for it.

Toward a private destination every identity and machine finding is printed as a `WARNING` and the push lands, so the fleet's private working repositories stay usable; the vulnerability count is not reported there at all.

### What it reads, and what it does not

The range is the one `.githooks/pre-push` scans: what the destination does not already advertise.
A leak already published is therefore not re-read, and cannot make every later push of that repository unpushable.
A merge is read with `--diff-merges=remerge`, so a conflict resolution is examined and a merge of already published work is not.

Binary content is not read, and a bare `N open alerts` with no security qualifier is not a finding.
That second limit is a measured trade: over this repository's own history the unqualified form fired four times, and three were false - a threshold, and a log format a test asserts twice - while the fourth, a real census line, is the one the narrower pattern now misses.

Cost, measured 2026-09-17: 0.11s to derive the needles, 0.15s for an ordinary one-commit push, 0.67s for this repository's whole history as a first push.

`test-exposure-scan.sh` drives every class through real pushes, masks and all, including a new branch over an already-published leak, the no-`scutil` refusal, and this repository's own history as a first push to prove its fixtures do not fire.
`test-global-hooks.sh` pins the dispatch.

### Release artifacts

The push gate reads no binary, and a compiled release carries what it was built from: a Rust panic location embeds the absolute path of every crate source, so an unremapped build holds the builder's home directory.
Measured 2026-10-20 with `artifact-scan.py` over one desktop app's last local release build: 1131 `machine.home-path` hits in the app binary and 22 in the `whisper-server` sidecar.

`artifact-scan.py <file-or-directory>...` runs the same derived needles over every byte of each artifact, so there is one needle source and it cannot drift from the push gate.
A directory is walked, which covers a `.app` bundle, and a symlink's target text is read too.
Each needle is recompiled as a byte pattern, so a path followed by a stray high byte is still a hit.
It prints `class  count  path` per hit and never the value; a path that itself holds a needle is redacted.
It exits 0 when clean, 1 on any `machine.*` hit, and 2 for a missing, unreadable or absent argument, so an artifact that was not read never passes.
It is release tooling and not a hook: `install.sh` does not deploy it, and a release script calls it from a checkout of this repository before it signs or notarises.
A compressed disk image is not meaningfully scanned, so scan the files that go into it.

The fix belongs at the build, with `--remap-path-prefix` (rustc) or `-ffile-prefix-map` (clang); `trim-paths` in a Cargo profile is the better tool once it is stable.
It was not on cargo 1.99.0, measured 2026-10-20: `feature trim-paths is required`.
`test-artifact-scan.sh` plants this machine's values into random bytes at run time and drives every class, the directory walk and each exit code.

## This is an accident-catcher, not a control

`git push --no-verify` bypasses every hook, and so does deleting the file.
The gate stops an agent or a human committing a credential by mistake.
It stops nobody who means to.
The CI backstop above narrows that to what never reaches CI either, but it does not close it: a marked asset can still be published from a fork, a release artefact, or anywhere outside these repositories.

Read it as the thing that catches the mistake, and never as the thing that makes a leak impossible.

## Origin-side enforcement is not part of these gates

Every gate described here is local.
Whether GitHub itself rejects a push carrying a secret depends on the repository, not on anything in this directory.

- Secret scanning and push protection are free on public repositories and run server-side.
- On a private repository GitHub scopes them to repositories **owned by an organization** with GitHub Secret Protection on Team or Enterprise Cloud: "Secret scanning alerts for users can be enabled on any free public repository that you own."
  A private repository owned by a user account has no add-on that covers it.
- Pre-receive hooks are GitHub Enterprise Server only, confirmed rather than assumed: `GET /admin/pre-receive-hooks` against `api.github.com` answers `404`.

Where server-side scanning is unavailable, CI is the only server-side backstop: `.github/workflows/shared-secret-scan.yml` re-scans full history after the push, which catches what was already published rather than preventing it.
That backstop is a detector, not a gate.

## The gates run together

The secret scan, the watermark gate, the exposure gate and the signature check read the same buffered ref list and do not depend on one another, so the dispatcher starts all four at once and waits for them.
Run one after another, a 223-commit first push took 29.1 s (gitleaks 11.96 s, watermark 10.78 s, exposure 5.78 s); together it takes about the slowest of them.
`check-orphan-dirs` and `git lfs pre-push` stay after them, in order, because git-lfs uploads objects: a refused push must not have uploaded anything.
`git lfs pre-push` runs only for a repository that holds `lfs/objects` or whose pushed tips' `.gitattributes` name `filter=lfs`: it cost about 0.9 s a push with nothing to send (measured 2026-11-02), and no gated clone tracked an LFS file; `test-global-hooks.sh` section 6 pins all three cases.

Each gate writes to its own file, and the dispatcher prints each file whole, in a fixed order (gitleaks, watermark, exposure, signature), as that gate finishes.
Two failures therefore read as two intact blocks and never as interleaved lines.
Every gate runs even when an earlier one fails, so one push reports every problem rather than one per attempt.
A gate that exits non-zero fails the push, and one killed by a signal fails it too and says so, because it printed nothing of its own.

Every file a gate needs is checked before any gate starts, so a half-deployed machine refuses at once with `install.sh deploy` as the remedy instead of after the first scanner.
The gates' `git ls-remote` calls now run concurrently, so a destination that needs an interactive SSH passphrase or host-key prompt could prompt several times at once.
Every fleet remote is HTTPS through a credential helper and git over SSH cannot resolve in the sandbox, so no prompt arises here.

A killed push leaves nothing behind: the dispatcher traps `HUP`, `INT` and `TERM`, kills each gate and its children, and removes its temp directory.
The gates stay in the hook's own process group on purpose, so one that must prompt (an ssh passphrase for `git ls-remote`) still can; a background group that reads the terminal is stopped, which would hang the push.
`test-global-hooks.sh`, section 12, pins all of this with stub scanners that only succeed when they see the others running beside them.

The Python gates take their range from `pushrange.py`, one function that asks the destination what it advertises.
The watermark gate used to read `--remotes=<name>` instead, which is empty for a push by URL, so it scanned a whole history (3,560 blobs, 7.7 s for a 12-commit push) while the other two read 12 commits.
All three now report the same commit count for that push; `test-global-hooks.sh`, section 12c, asserts it.
Refs that point at one commit are one range, so `git push --all` over 600 branches reads that history once: the whole hook took 17.2 s before and 8.7 s after, of which 4.6 s is `git lfs pre-push`.
`.githooks/pre-push` keeps its own copy of the logic in shell, because it is byte-pinned across the fleet and cannot import a module.

`install.sh` deploys the module before the files that import it and the dispatcher last, because a deploy is a series of renames and a push that lands in the middle runs whatever is there.
A push mid-deploy meets an old dispatcher over new parts, never a new one over parts that are not there yet.

## The signature check

`signature-check.py` refuses a push to `refs/heads/main` that introduces a commit with no signature, and says nothing about any other ref.

That is the signing policy decided in plan r5 (review r4, section 3.2), which supersedes the earlier "refuse every unsigned commit".
SSH signing is kept over gitsign, because GitHub does not show gitsign signatures as verified.
Signatures are enforced on main only, through GitHub-signed squash merges by the merger App.
Branch commits may be unsigned, because a commit made with an App token is unsigned by design, so refusing them at push would fail every App-driven branch.
A push to main is the one place where an unsigned commit is a violation rather than a fact about how the work was made.

It asks only whether a `gpgsig` header is present, never whether it verifies.
Presence is one `git cat-file --batch` over the pushed range, 60-70 ms for a 223-commit history including interpreter start; verification is `git log --format=%G?`, which took 3,441 ms for the same range and needs an allowed-signers file.
GitHub's required-signatures rule on main is what verifies; this check is the earlier, local tripwire for a commit nobody signed.
The header block ends at the first blank line, so a commit message that quotes a `gpgsig` line is still an unsigned commit.

The range is the commits the destination does not already hold, from `pushrange.py`, so an unsigned commit already on main does not block a later signed one.
A range it cannot read refuses, as every gate here does.
Only `main` is named: the fleet's default branch is `main` everywhere, and a second name is one more way to be wrong on a machine-wide hook.
There is no bypass variable; `git push --no-verify` skips every hook, as it always has.

## Latency

Measured 2026-08-17, five pushes each after a warm-up, throwaway repositories with a local bare remote:

| Shape | Per push | Delta |
|---|---|---|
| Repository not on the allowlist | 0.31-0.33s | unchanged |
| Allowlisted, scanned by this hook | 0.44-0.46s | **+0.13s** |
| Allowlisted, `core.hooksPath=.githooks` already ran the scan | 0.44-0.46s | +0.13s, scanned once |
| Same, with the repository hook drifted so the skip does not apply | 0.57-0.80s | +0.26s, scanned twice |

The last row is what the byte comparison in the dispatcher avoids.
When a repository routes git's hooks elsewhere, git did not invoke this file - the repository's own hook chained here - and if that hook is byte-identical to the deployed scanner, the scan has already run on this same ref list.
The skip is inferred from `git config --local core.hooksPath` and a `cmp`, so a push cannot claim it: a repository can only skip the scan by having actually run it, and a drifted copy is scanned again by the canonical one.

Measured 2026-10-16 on the same 223-commit history (median of three, a local bare destination, remote-tracking refs removed so the push is by URL as a delivery push is, `gh` stubbed to answer private so exposure warns instead of refusing):

| Push | Serial dispatcher | Concurrent gates |
|---|---|---|
| 223-commit first push to an empty destination | 16.3 s | 9.5 s |
| 12-commit new branch, base already at the destination | 1.96 s | 1.58 s |
| 1-commit update of an existing branch | 0.97 s | 0.81 s |

The earlier 29.1 s included two GitHub `ls-remote` round trips of 1.46 s each; this destination is local and has none, and the rest of the gap to the 16.3 s serial figure here is not explained.
On a GitHub destination there are now three such round trips (the watermark gate asks too), made together, so they cost one trip's wall time rather than two.
What is left of the 12-commit case is the watermark gate's exiftool start (0.7 s) and `git lfs pre-push` (0.6 s), which runs after the gates for the reason above.

**The worst case is a first push of a branch to a destination that holds none of its history.**
The whole branch is then genuinely being published there, and all of it is scanned.
For `automation` that is 818 commits and 24.3MB in 27.6s, measured 2026-08-17.

What a new branch excludes comes from the destination's own advertisement - one `git ls-remote` of the URL git passes as `$2`, then only the advertised shas that resolve locally.
`$2` rather than the remote name in `$1`, because a `remote.<name>.pushurl` splits the two and `$1` names the fetch URL: asking it excluded everything a mirror held and pushed a secret-carrying commit to an empty destination unscanned.
Until 2026-09-02 it came from remote-tracking refs instead, which a push by URL does not have at all, so that 27.6s shape was paid on **every** first delivery push of every PR branch rather than only on a genuinely fresh destination, and a fork's first pipeline push was refused over inherited upstream commits its destination was already serving.
A sha we do not have is not excluded, and an `ls-remote` that fails falls back to the old, wider range: both errors scan more, never less.
The ask costs one round trip on a new-branch push and nothing at all on any other - 1.32-1.45s to github.com from here, three runs on 2026-09-02, against the 27.6s full-history scan it replaces on every first delivery push.
No destination path narrows that range.
Until 2026-12-07 a push into the no-mistakes pipeline's staging bares under `~/.no-mistakes/repos/` also excluded everything any remote held; the pipeline was retired that day and the exemption with it, so an empty bare there is scanned in full like any other, which `.ci/gitleaks/test-pre-push.sh` (N7) and `test-global-hooks.sh` (12b) pin.

## What a refusal looks like

A tool that pushes with plain `git push <remote> HEAD:<ref>` and no `--no-verify` fails its push step on a refusal, and git's stderr - the hook's own message - comes back with it:

```text
gitleaks-pre-push: secrets found in the commits being pushed. Push refused.
gitleaks-pre-push: rotate the credential first - rewriting history does not un-leak it.
```

That is not a transient failure and re-running the step will not clear it.
Rotate the credential first, then remove it from the range.
Do not reach for `--no-verify`: it would push the credential to the gate remote, which is a real publish.

## Commands

```bash
system-maintenance/git-hooks/install.sh deploy   # repo -> ~/.git-hooks, and set global core.hooksPath
system-maintenance/git-hooks/install.sh check    # report drift, exit 1 if any
system-maintenance/git-hooks/test-global-hooks.sh              # ~30s, offline
GLOBAL_HOOKS_E2E=1 system-maintenance/git-hooks/test-global-hooks.sh   # adds one real networked clone
```

`deploy` is one way on purpose.
`~/.git-hooks` holds scripts git executes on every commit, checkout and push, so it is a code-execution surface with the same standing as a directory on `$PATH`; a sync-back would let anything that can write it launder itself into the repository as "the current config".
`check` prints the exact `cp` for either direction instead, so adopting a live change stays a deliberate act that lands in a diff.

```bash
system-maintenance/git-hooks/test-watermark-scan.py            # ~11s, offline; needs exiftool, ffmpeg, qpdf, magick
system-maintenance/git-hooks/test-exposure-scan.sh             # ~8s, offline; real pushes through the exposure gate
system-maintenance/git-hooks/test-artifact-scan.sh             # offline; planted values in random bytes through the release-artifact scan
system-maintenance/git-hooks/test-signature-check.sh           # ~1s, offline; main refuses an unsigned commit, a branch does not
system-maintenance/git-hooks/test-pre-commit.sh               # offline; real commits against a stubbed USB listing
system-maintenance/git-hooks/exposure-scan.py needles           # which identifier classes this machine yields, never the values
.ci/test-watermark-scan-workflow.sh                            # ~6s, offline; the CI backstop's scan body under bash -e
```

Those four binaries are `need`ed rather than skipped by `.ci/check.sh secrets`, and CI installs all four.
A suite that skipped a writer would report a pass over a writer nothing measured, which is this repository's dominant defect in its own words.

`test-global-hooks.sh` runs entirely against a throwaway `HOME` and proves that scoping - it digests the real `~/.git-hooks` before and after the deploy and aborts if it changed - before it runs anything destructive.
The opt-in networked case clones `Abhijeet34/papertrace` and is deliberately not auto-skipped on failure: an auto-skip would report a pass on a machine where the network or the credentials are gone, which is the state where the answer matters.

## Related

- `.githooks/pre-push` - the canonical secret scanner, deployed here as `gitleaks-pre-push`. It fails closed and does not trust gitleaks' exit code alone; its header carries the measurement. It runs a repository's `.githooks/pre-push.local` last, and only as that repository's own hook.
- `watermark-scan.py`, `watermark-allow.conf`, `watermark-optout.conf` - the no-watermarking gate and its two rule files, all three deployed by `install.sh`.
- `exposure-scan.py`, `test-exposure-scan.sh` - the exposure gate and its suite.
- `artifact-scan.py`, `test-artifact-scan.sh` - the release-artifact scan and its suite; release tooling, not deployed by `install.sh`.
- `signature-check.py`, `test-signature-check.sh` - the signature check and its suite.
- `pre-commit`, `test-pre-commit.sh` - the YubiKey notice and its suite.
- `pushrange.py` - the pushed range the three Python gates share.
- `test-watermark-scan.py` - the gate's own suite: a fixture per rule, each re-graded once neutralised, the three legitimate contexts, both rule files' contracts, the `clean`/`verify` verbs, and the refusal when exiftool is gone. `test-global-hooks.sh` pins the dispatch around it.
- `.ci/gitleaks/sync.sh` - copies that hook, `commit-msg`, `pre-commit` and `.gitleaks.toml` out to the sibling repositories, and sets `core.hooksPath` there.
- `.ci/gitleaks/test-pre-push.sh` - pins the scanner's own refusal behaviour, where `test-global-hooks.sh` pins the machine-wide dispatch around it.
- `.github/workflows/shared-secret-scan.yml` - the CI backstop, and the only server-side check available on this plan.
