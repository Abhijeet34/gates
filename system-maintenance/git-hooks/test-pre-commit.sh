#!/usr/bin/env bash
# The pre-commit hook refuses, before the message editor, a commit whose ssh
# signature needs a security key that is not attached, and passes the rest.
#
#   system-maintenance/git-hooks/test-pre-commit.sh
#
# Every case is a real `git commit` in a throwaway repository whose hooks
# directory holds only this hook. One file stands for the USB bus, in
# ioreg's own format: the hook's probe reads it, and so does the stub signer
# that plays ssh-keygen and fails with git's real words when no YubiKey is on
# it, so a case with no hook shows the failure the owner saw.
set -uo pipefail

SRC=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)/pre-commit
command -v python3 >/dev/null 2>&1 || { echo "test-pre-commit: python3 not installed" >&2; exit 2; }
command -v ssh-keygen >/dev/null 2>&1 || { echo "test-pre-commit: ssh-keygen not installed" >&2; exit 2; }

TMP=$(mktemp -d "${TMPDIR:-/tmp}/pre-commit-test.XXXXXX") || exit 2
trap 'rm -rf "$TMP"' EXIT
export HOME="$TMP/home" XDG_CONFIG_HOME="$TMP/home/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
mkdir -p "$HOME" "$TMP/hooks"
# Absent on the red run, before the hook exists: the cases then show git's own failure.
[ -r "$SRC" ] && cp "$SRC" "$TMP/hooks/pre-commit" && chmod +x "$TMP/hooks/pre-commit"
USB="$TMP/usb"
export GATES_YUBIKEY_PROBE="cat '$USB'"
# ioreg -p IOUSB -l lines for one device: vendor id in decimal, then its serial.
device() { printf '    "idVendor" = %s\n    "USB Serial Number" = "%s"\n' "$1" "$2"; }

# A public key of the sk type with a random point; nothing ever signs with it.
python3 -c '
import base64, os, struct
s = lambda b: struct.pack(">I", len(b)) + b
t = b"sk-ssh-ed25519@openssh.com"
print(t.decode(), base64.b64encode(s(t) + s(os.urandom(32)) + s(b"ssh:")).decode(), "yubikey1-test")
' > "$TMP/id_sk.pub" || exit 2
cp "$TMP/id_sk.pub" "$HOME/id_sk.pub"
ssh-keygen -q -t ed25519 -N '' -C plain -f "$TMP/id_plain" || exit 2

# Plays `ssh-keygen -Y sign -n git -f <key> <file>`: an sk key signs only when attached.
cat > "$TMP/signer" <<STUB
#!/bin/sh
: > "$TMP/signer-ran"
while getopts Y:n:f:U o; do [ "\$o" = f ] && key=\$OPTARG; done
shift \$((OPTIND - 1))
case \$key in *.pub) ;; *) [ -r "\$key.pub" ] && key=\$key.pub ;; esac
if head -c 3 "\$key" | grep -q '^sk-' && ! grep -q '"idVendor" = 4176\$' "$USB"; then
    echo "Couldn't sign message: device not found?" >&2
    exit 255
fi
printf -- '-----BEGIN SSH SIGNATURE-----\nU1NIU0lH\n-----END SSH SIGNATURE-----\n' > "\$1.sig"
STUB
cat > "$TMP/editor" <<STUB
#!/bin/sh
: > "$TMP/editor-ran"
echo 'feat: a change' > "\$1"
STUB
chmod +x "$TMP/signer" "$TMP/editor"
export GIT_EDITOR="$TMP/editor"

failed=0 n=0
fail() { printf '\033[31mFAIL\033[0m %s\n' "$1" >&2; failed=$((failed + 1)); }

# attempt <description> <refuse|pass|git-refuses> <bus: none|yk1|yk2|both|other> <signingkey or ""> [git -c args...]
attempt() {
    local desc=$1 want=$2 key=$4 repo
    case $3 in
        none) : ;;
        yk1) device 4176 11111111 ;;
        yk2) device 4176 22222222 ;;
        both) device 4176 11111111 && device 4176 22222222 ;;
        # An Apple keyboard: a USB device, not a security key.
        other) device 1452 KBD0001 ;;
    esac > "$USB"
    shift 4
    n=$((n + 1)) repo="$TMP/r$n"
    rm -f "$TMP/signer-ran" "$TMP/editor-ran"
    git init -q --template= -b main "$repo"
    git -C "$repo" config user.name test
    git -C "$repo" config user.email test@users.noreply.github.com
    git -C "$repo" config core.hooksPath "$TMP/hooks"
    git -C "$repo" config gpg.format ssh
    git -C "$repo" config gpg.ssh.program "$TMP/signer"
    git -C "$repo" config commit.gpgsign true
    [ -z "$key" ] || git -C "$repo" config user.signingkey "$key"
    echo hi > "$repo/f" && git -C "$repo" add f
    (cd "$repo" && git "$@" commit) > "$TMP/out" 2>&1
    local rc=$? landed=no
    git -C "$repo" rev-parse -q --verify HEAD >/dev/null && landed=yes
    case $want in
        refuse)
            { [ "$rc" -ne 0 ] && [ "$landed" = no ]; } || fail "$desc: expected a refusal (exit $rc, commit landed: $landed)"
            [ ! -e "$TMP/editor-ran" ] || fail "$desc: the message editor opened before the refusal"
            [ ! -e "$TMP/signer-ran" ] || fail "$desc: signing was attempted: $(head -c 300 "$TMP/out")"
            ;;
        pass)
            { [ "$rc" -eq 0 ] && [ "$landed" = yes ]; } || fail "$desc: expected the commit to land (exit $rc): $(head -c 300 "$TMP/out")"
            ;;
        git-refuses)
            # The hook stood aside and git's own failure is what stopped it.
            [ "$rc" -ne 0 ] || fail "$desc: expected git to refuse"
            ! grep -qF 'YubiKey needed' "$TMP/out" || fail "$desc: the hook refused instead of standing aside"
            ;;
    esac
}
said() { grep -qF -- "$2" "$TMP/out" || fail "$1: no '$2' in: $(head -c 300 "$TMP/out")"; }

msg='YubiKey needed: plug in YubiKey 1 or YubiKey 2 and commit again.'

attempt "sk key, no YubiKey" refuse none "$TMP/id_sk.pub"
said "sk key, no YubiKey" "$msg"
attempt "sk key, only a non-Yubico device" refuse other "$TMP/id_sk.pub"
said "only a non-Yubico device" "$msg"
attempt "sk key, YubiKey 1 in" pass yk1 "$TMP/id_sk.pub"
[ -e "$TMP/editor-ran" ] || fail "YubiKey 1 in: the message editor did not run"
attempt "sk key, YubiKey 2 in: the fallback signs too" pass yk2 "$TMP/id_sk.pub"
attempt "sk key, both in" pass both "$TMP/id_sk.pub"

attempt "signingkey names the private half; the .pub beside it is read" refuse none "$TMP/id_sk"
said "private-half path" "$msg"
# shellcheck disable=SC2088  # a literal "~/" is what git config holds and the hook expands
attempt "signingkey under ~/" refuse none "~/id_sk.pub"
said "signingkey under ~/" "$msg"
attempt "key:: literal" refuse none "key::$(cat "$TMP/id_sk.pub")"
said "key:: literal" "$msg"

# The selector a later change adds: no signingkey, a command that names the key.
printf '#!/bin/sh\necho "key::%s"\n' "$(cat "$TMP/id_sk.pub")" > "$TMP/keycmd" && chmod +x "$TMP/keycmd"
attempt "defaultKeyCommand, no YubiKey" refuse none "" -c gpg.ssh.defaultKeyCommand="$TMP/keycmd"
said "defaultKeyCommand, no YubiKey" "$msg"
attempt "defaultKeyCommand, YubiKey 2 in" pass yk2 "" -c gpg.ssh.defaultKeyCommand="$TMP/keycmd"
attempt "no signingkey and no defaultKeyCommand" git-refuses none ""
said "no key configured" "user.signingkey or gpg.ssh.defaultKeyCommand needs to be configured"

attempt "plain ed25519 key, nothing attached" pass none "$TMP/id_plain.pub"
attempt "commit.gpgsign off" pass none "$TMP/id_sk.pub" -c commit.gpgsign=false
[ ! -e "$TMP/signer-ran" ] || fail "commit.gpgsign off: the commit was signed"
# openpgp signing is gpg's business; a stub gpg that signs keeps the case on the hook's verdict.
printf '#!/bin/sh\ncat >/dev/null\necho SIG\nprintf "\\n[GNUPG:] SIG_CREATED D 1 8 00 0 X\\n" >&2\n' > "$TMP/gpg" && chmod +x "$TMP/gpg"
attempt "gpg.format openpgp" pass none "$TMP/id_sk.pub" -c gpg.format=openpgp -c gpg.program="$TMP/gpg"
attempt "bot committer" git-refuses none "$TMP/id_sk.pub" -c "user.name=builder[bot]"
said "bot committer" "Couldn't sign message"

if [ "$failed" -ne 0 ]; then
    echo "test-pre-commit: $failed checks failed across $n cases" >&2
    exit 1
fi
echo "test-pre-commit: all $n cases passed"
