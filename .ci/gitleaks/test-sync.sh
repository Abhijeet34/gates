#!/usr/bin/env bash
# Prove sync.sh reaches a LINKED WORKTREE, and still refuses what it should.
#
#   .ci/gitleaks/test-sync.sh
#
# The distributor guarded its targets with `[ -d "$target/.git" ]`, and in a
# linked worktree `.git` is a pointer file, so it refused every worktree - which
# is where every task in this fleet runs, so the documented one-command re-sync
# had never been runnable in the place it is needed. It was found when the
# no-mistakes mirror's .gitleaks.toml had drifted and the fix would not run.
#
# Both directions are pinned: an ordinary checkout and a worktree both install
# and verify clean, while a plain directory and a subdirectory of a repository
# are still refused - a target that is not a working tree's top level would
# scatter the two files where nothing reads them.
set -uo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P) || exit 2
SYNC="$ROOT/.ci/gitleaks/sync.sh"
CONFIG="$ROOT/.gitleaks.toml"
HOOK="$ROOT/.githooks/pre-push"
COMMIT_MSG="$ROOT/system-maintenance/git-hooks/commit-msg"
PRE_COMMIT="$ROOT/system-maintenance/git-hooks/pre-commit"
[ -x "$SYNC" ] || { echo "test-sync: cannot execute $SYNC" >&2; exit 2; }

TMP=$(mktemp -d) || exit 2
trap 'rm -rf "$TMP"' EXIT

# Same reason as test-pre-push.sh: the fixtures must not inherit this machine's
# core.hooksPath, and sync.sh sets that key as part of installing.
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null

# Plays `ssh-keygen -Y sign`: writes a signature for the file it is handed, so a
# commit the hook lets through can be signed without a real key.
printf '#!/bin/sh\nfor f; do :; done\nprintf "%%s\\n" "-----BEGIN SSH SIGNATURE-----" U1NIU0lH "-----END SSH SIGNATURE-----" >"$f.sig"\n' >"$TMP/signer"
chmod +x "$TMP/signer"

failed=0
check() { # description expected-rc actual-rc
    [ "$2" -eq "$3" ] && return 0
    printf '\033[31mFAIL\033[0m %s (expected exit %s, got %s)\n' "$1" "$2" "$3" >&2
    failed=$((failed + 1))
}

git init --quiet -b main "$TMP/checkout"
git -C "$TMP/checkout" config user.name test
git -C "$TMP/checkout" config user.email test@example.invalid
git -C "$TMP/checkout" config commit.gpgsign false
echo seed >"$TMP/checkout/README.md"
git -C "$TMP/checkout" add -A
git -C "$TMP/checkout" commit --quiet -m seed
git -C "$TMP/checkout" worktree add --quiet -b feature "$TMP/worktree"

[ -f "$TMP/worktree/.git" ] || { echo "test-sync: fixture worktree has no .git pointer file" >&2; exit 2; }

for target in "$TMP/checkout" "$TMP/worktree"; do
    kind=$(basename "$target")

    "$SYNC" "$target" >/dev/null 2>&1
    check "sync installs into a $kind" 0 $?

    "$SYNC" --check "$target" >/dev/null 2>&1
    check "--check is clean right after installing into a $kind" 0 $?

    [ -x "$target/.githooks/pre-push" ] && rc=0 || rc=1
    check "the hook lands executable in a $kind" 0 "$rc"

    printf '\n# drift\n' >>"$target/.gitleaks.toml"
    "$SYNC" --check "$target" >/dev/null 2>&1
    check "--check reports an edited config in a $kind" 1 $?

    "$SYNC" "$target" >/dev/null 2>&1
    "$SYNC" --check "$target" >/dev/null 2>&1
    check "re-syncing a $kind restores the canonical copy" 0 $?

    # The hook half of the same question. It went unasserted here while the
    # config half was pinned in CI as well, which is the asymmetry that let four
    # repositories run a hook 27 lines behind canonical with every check green.
    printf '\n# drift\n' >>"$target/.githooks/pre-push"
    "$SYNC" --check "$target" >/dev/null 2>&1
    check "--check reports an edited hook in a $kind" 1 $?

    "$SYNC" "$target" >/dev/null 2>&1
    "$SYNC" --check "$target" >/dev/null 2>&1
    check "re-syncing a $kind restores the canonical hook" 0 $?

    # Byte-perfect content, and the gate does not run. The exec bit is asked in
    # CI too, of the committed mode; core.hooksPath is asked only here, because
    # it is repository config no commit and no checkout carries.
    chmod -x "$target/.githooks/pre-push"
    "$SYNC" --check "$target" >/dev/null 2>&1
    check "--check reports a hook that is not executable in a $kind" 1 $?
    chmod +x "$target/.githooks/pre-push"

    # commit-msg rides the same path as pre-push, because core.hooksPath=.githooks
    # replaces the global hooks directory and so silences ~/.git-hooks/commit-msg.
    # The behaviour is asserted, not just the bytes: an agent co-author line is
    # refused and a human one is not.
    printf 'x\n' >"$target/change.txt"
    git -C "$target" add change.txt
    git -C "$target" -c user.name=test -c user.email=test@example.invalid commit --quiet \
        -m 'refuse me' -m 'Co-authored-by: Codex <codex@openai.com>' >/dev/null 2>&1
    check "an agent co-author commit is refused in a $kind" 1 $?
    git -C "$target" -c user.name=test -c user.email=test@example.invalid commit --quiet \
        -m 'accept me' -m 'Co-authored-by: Jane Doe <jane@example.invalid>' >/dev/null 2>&1
    check "a human co-author commit succeeds in a $kind" 0 $?

    printf '\n# drift\n' >>"$target/.githooks/commit-msg"
    "$SYNC" --check "$target" >/dev/null 2>&1
    check "--check reports an edited commit-msg in a $kind" 1 $?
    "$SYNC" "$target" >/dev/null 2>&1
    "$SYNC" --check "$target" >/dev/null 2>&1
    check "re-syncing a $kind restores the canonical commit-msg" 0 $?

    rm "$target/.githooks/commit-msg"
    "$SYNC" --check "$target" >/dev/null 2>&1
    check "--check reports a missing commit-msg in a $kind" 1 $?
    "$SYNC" "$target" >/dev/null 2>&1

    chmod -x "$target/.githooks/commit-msg"
    "$SYNC" --check "$target" >/dev/null 2>&1
    check "--check reports a commit-msg that is not executable in a $kind" 1 $?
    chmod +x "$target/.githooks/commit-msg"

    # pre-commit rides the same path, for the YubiKey notice: a commit whose
    # signature needs an absent security key is refused before the editor. The
    # probe is stubbed, so the bus reads empty or holds a Yubico device (0x1050).
    sk=(-c user.name=test -c user.email=test@example.invalid -c commit.gpgsign=true -c gpg.format=ssh
        -c "user.signingKey=key::sk-ssh-ed25519@openssh.com AAAAtest" -c "gpg.ssh.program=$TMP/signer")
    nokey=: key='echo "    \"idVendor\" = 4176"'
    commit() { # <probe> <message>: commits one new file as a signer of an sk key
        printf '%s\n' "$2" >"$target/$2.txt"
        git -C "$target" add "$2.txt"
        GATES_YUBIKEY_PROBE=$1 git -C "$target" "${sk[@]}" commit --quiet -m "$2" 2>"$TMP/err"
    }
    commit "$nokey" no-key-$kind
    check "a commit with no YubiKey attached is refused in a $kind" 1 $?
    grep -qx 'YubiKey needed: plug in YubiKey 1 or YubiKey 2 and commit again.' "$TMP/err" && rc=0 || rc=1
    check "the refusal tells the owner to plug in a YubiKey in a $kind" 0 "$rc"
    git -C "$target" reset --quiet
    commit "$key" with-key-$kind
    check "a commit with a YubiKey attached succeeds in a $kind" 0 $?

    # The repository's own pre-commit is a tracked, executable pre-commit.local,
    # as pre-push.local is for pre-push, and runs only once the notice passed.
    printf '#!/bin/sh\n: >"%s/own-ran"\nexit "${OWN_RC:-0}"\n' "$TMP" >"$target/.githooks/pre-commit.local"
    chmod +x "$target/.githooks/pre-commit.local"
    git -C "$target" add .githooks/pre-commit.local
    rm -f "$TMP/own-ran"
    commit "$key" own-hook-$kind
    check "a commit with a YubiKey and the repository's own pre-commit succeeds in a $kind" 0 $?
    [ -e "$TMP/own-ran" ] && rc=0 || rc=1
    check "the repository's own pre-commit runs in a $kind" 0 "$rc"
    rm -f "$TMP/own-ran"
    commit "$nokey" own-no-key-$kind
    check "the notice still refuses with the repository's own pre-commit in a $kind" 1 $?
    [ ! -e "$TMP/own-ran" ] && grep -q 'YubiKey needed' "$TMP/err" && rc=0 || rc=1
    check "the notice runs first and the repository's own pre-commit does not in a $kind" 0 "$rc"
    git -C "$target" reset --quiet
    OWN_RC=3 commit "$key" own-fails-$kind
    check "a failing repository pre-commit refuses the commit in a $kind" 1 $?
    git -C "$target" reset --quiet
    git -C "$target" rm --quiet --cached .githooks/pre-commit.local
    commit "$key" own-untracked-$kind
    check "an untracked pre-commit.local refuses the commit in a $kind" 1 $?
    git -C "$target" reset --quiet
    # The machine-wide copy runs from ~/.git-hooks in every clone, so it must
    # never execute a file a repository brings with it.
    mkdir -p "$TMP/global" && cp "$PRE_COMMIT" "$TMP/global/pre-commit"
    git -C "$target" add .githooks/pre-commit.local
    git -C "$target" config core.hooksPath "$TMP/global"
    rm -f "$TMP/own-ran"
    commit "$key" global-copy-$kind
    check "the machine-wide pre-commit commits with a YubiKey in a $kind" 0 $?
    [ ! -e "$TMP/own-ran" ] && rc=0 || rc=1
    check "the machine-wide pre-commit does not run the repository's pre-commit.local in a $kind" 0 "$rc"
    git -C "$target" config core.hooksPath .githooks
    git -C "$target" rm --quiet .githooks/pre-commit.local
    git -C "$target" -c commit.gpgsign=false -c user.name=test -c user.email=test@example.invalid commit --quiet -m "drop pre-commit.local"

    printf '\n# drift\n' >>"$target/.githooks/pre-commit"
    "$SYNC" --check "$target" >/dev/null 2>&1
    check "--check reports an edited pre-commit in a $kind" 1 $?
    rm "$target/.githooks/pre-commit"
    "$SYNC" --check "$target" >/dev/null 2>&1
    check "--check reports a missing pre-commit in a $kind" 1 $?
    "$SYNC" "$target" >/dev/null 2>&1
    chmod -x "$target/.githooks/pre-commit"
    "$SYNC" --check "$target" >/dev/null 2>&1
    check "--check reports a pre-commit that is not executable in a $kind" 1 $?
    chmod +x "$target/.githooks/pre-commit"

    git -C "$target" config --unset core.hooksPath
    "$SYNC" --check "$target" >/dev/null 2>&1
    check "--check reports core.hooksPath unset in a $kind" 1 $?
    git -C "$target" config core.hooksPath .githooks
done

mkdir -p "$TMP/plain" "$TMP/worktree/sub"
"$SYNC" --check "$TMP/plain" >/dev/null 2>&1
check "a directory that is no working tree is refused" 1 $?
"$SYNC" --check "$TMP/worktree/sub" >/dev/null 2>&1
check "a subdirectory of a working tree is refused" 1 $?
# A bare repository answers an empty --show-prefix at exit 0, so it is the one
# target the top-level test cannot refuse on its own.
git init --quiet --bare "$TMP/bare.git"
"$SYNC" --check "$TMP/bare.git" >/dev/null 2>&1
check "a bare repository is refused" 1 $?

# The digests are one per synced file, so each must answer without a target
# and answer its own canonical file. A `--digest` that printed the wrong file's
# hash would send a comparison by hand to the wrong file, so the pairing is
# asserted rather than the format.
digest=$("$SYNC" --digest)
check "--digest exits clean with no target" 0 $?
[ "$digest" = "$(shasum -a 256 "$CONFIG" | cut -d' ' -f1)" ] && rc=0 || rc=1
check "--digest prints the canonical config's sha256" 0 "$rc"

hook_digest=$("$SYNC" --digest hook)
check "--digest hook exits clean with no target" 0 $?
[ "$hook_digest" = "$(shasum -a 256 "$HOOK" | cut -d' ' -f1)" ] && rc=0 || rc=1
check "--digest hook prints the canonical hook's sha256" 0 "$rc"
[ "$hook_digest" != "$digest" ] && rc=0 || rc=1
check "the two digests are of different files" 0 "$rc"

cm_digest=$("$SYNC" --digest commit-msg)
check "--digest commit-msg exits clean with no target" 0 $?
[ "$cm_digest" = "$(shasum -a 256 "$COMMIT_MSG" | cut -d' ' -f1)" ] && rc=0 || rc=1
check "--digest commit-msg prints the canonical commit-msg's sha256" 0 "$rc"

"$SYNC" --digest nonsense >/dev/null 2>&1
check "--digest refuses a name that is neither file" 2 $?

# A clean --check is silent about everything EXCEPT what it opened, and that one
# line is the difference between "no drift" and "reached nothing". The topgrade
# fleet step reads this output, so a silent success there would certify five
# repositories nobody looked at.
out=$("$SYNC" --check "$TMP/checkout" 2>&1)
[ "$out" = "checked $TMP/checkout" ] && rc=0 || rc=1
check "a clean --check names the repository it examined" 0 "$rc"
[ -z "$("$SYNC" --check "$TMP/plain" 2>/dev/null)" ] && rc=0 || rc=1
check "a target it could not examine gets no 'checked' line" 0 "$rc"

pc_digest=$("$SYNC" --digest pre-commit)
check "--digest pre-commit exits clean with no target" 0 $?
[ "$pc_digest" = "$(shasum -a 256 "$PRE_COMMIT" | cut -d' ' -f1)" ] && rc=0 || rc=1
check "--digest pre-commit prints the canonical pre-commit's sha256" 0 "$rc"

[ "$failed" -eq 0 ] && printf 'test-sync: all cases passed\n'
exit $((failed > 0))
