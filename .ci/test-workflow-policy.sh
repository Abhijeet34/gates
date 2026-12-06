#!/usr/bin/env bash
# Every workflow in this repository is callable by any repository once it is
# public, so three properties are enforced on every file under
# .github/workflows rather than remembered at review:
#
#   1. no trigger that runs a fork's code with this repository's token or
#      secrets: pull_request_target, workflow_run, issue_comment - matched
#      anywhere in the file, so the list form `on: [push, workflow_run]` and a
#      comment naming one are refused alike;
#   2. no self-hosted runner, which would hand a stranger's pull request a
#      machine that outlives the job;
#   3. no secret but GITHUB_TOKEN, and no `secrets: inherit`.
#
# One named exception: the trigger key line of owner-verify.yml, the verifier's
# stub, which must run in the default branch's context so a pull request cannot
# change what dispatches its own judge. It checks out and runs nothing of the
# pull request; any other forbidden word in that file is still refused.
#
# Each property is then shown refusing a deliberately added line, so the check
# cannot pass by matching nothing.

set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1

# A directory argument checks that one instead; .ci/gate-registry.toml proves the
# gate on one.
WORKFLOWS=${1:-.github/workflows}
failed=0
pass() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; failed=1; }

# Prints one line per violation, `file:line: text`; prints nothing when clean.
violations() { # <workflow dir>
    local dir=$1 f files=()
    # An array filled by a loop, not a word-split list, so a path holding a
    # space stays one file; not mapfile, which macOS's bash 3.2 lacks.
    while IFS= read -r f; do files+=("$f"); done \
        < <(find "$dir" -type f \( -name '*.yml' -o -name '*.yaml' \) | sort)
    [ "${#files[@]}" -gt 0 ] || { echo "$dir: no workflow files found"; return; }
    grep -HnE 'pull_request_target|workflow_run|issue_comment|self-hosted' "${files[@]}" \
        | grep -vE '(^|/)owner-verify\.yml:[0-9]+:  pull_request_target:$' || :
    grep -HnE 'secrets[[:space:]]*:[[:space:]]*inherit|secrets\[|secrets\.[A-Za-z0-9_]+' "${files[@]}" \
        | grep -vE 'secrets\.GITHUB_TOKEN([^A-Za-z0-9_]|$)' || :
    grep -HnoE 'secrets\.[A-Za-z0-9_]+' "${files[@]}" | grep -vE ':secrets\.GITHUB_TOKEN$' || :
}

found=$(violations "$WORKFLOWS" | sort -u)
count=$(find "$WORKFLOWS" -type f \( -name '*.yml' -o -name '*.yaml' \) | wc -l | tr -d ' ')
if [ -z "$found" ] && [ "$count" -gt 0 ]; then
    pass "$count workflow file(s): no forbidden trigger, no self-hosted runner, no secret but GITHUB_TOKEN"
else
    fail "workflow policy violated in $WORKFLOWS ($count file(s)):"
    printf '%s\n' "$found" | sed 's/^/     /'
fi

workdir=$(mktemp -d) || exit 2
trap 'rm -rf "$workdir"' EXIT

# One mutation per shape: copy the live directory, add the line to a copy of
# ci.yml, and require the check to name it. The copy's name holds a space, so a
# file list split into words fails here and not only where TMPDIR has one.
refuses() { # <label> <line to add>
    local label=$1 line=$2 dir="$workdir/m $RANDOM$RANDOM"
    cp -R "$WORKFLOWS" "$dir"
    printf '%s\n' "$line" >>"$dir/ci.yml"
    # Captured first: under pipefail, `grep -q` exiting at its first match
    # SIGPIPEs the producer and turns a hit into a false miss.
    local out
    out=$(violations "$dir")
    # More violations than the live tree has, rather than the added text itself,
    # because a secret is reported by name rather than by its whole line.
    if [ "$(grep -c . <<<"$out")" -gt "$(violations "$WORKFLOWS" | grep -c .)" ]; then
        pass "refuses an added $label"
    else
        fail "an added $label was not refused: $line"
    fi
}
refuses 'self-hosted runner'              '    runs-on: self-hosted'
refuses 'self-hosted runner label list'   '    runs-on: [self-hosted, linux]'
refuses 'pull_request_target trigger'     '  pull_request_target:'
refuses 'workflow_run trigger, list form' 'on: [push, workflow_run]'
refuses 'issue_comment trigger'           '  issue_comment:'
refuses 'named secret'                    '          NPM_TOKEN: ${{ secrets.NPM_TOKEN }}'
refuses 'secret beside GITHUB_TOKEN'      '          X: ${{ secrets.GITHUB_TOKEN }}${{ secrets.DEPLOY_KEY }}'
refuses 'secrets: inherit'                '    secrets: inherit'

# The stub's exception covers its trigger key line and nothing else in it.
dir="$workdir/stub"
cp -R "$WORKFLOWS" "$dir"
printf '%s\n' '# pull_request_target' 'on: [push, workflow_run]' >>"$dir/owner-verify.yml"
if [ "$(violations "$dir" | grep -c 'owner-verify\.yml:')" -eq 2 ]; then
    pass "refuses a forbidden word elsewhere in owner-verify.yml"
else
    fail "owner-verify.yml's exception reached past its trigger key line: $(violations "$dir" | grep 'owner-verify\.yml:')"
fi

# And the one secret that is allowed must stay allowed, or the check is
# refusing everything rather than measuring.
# The space in the name holds the file list to one argument per path.
dir="$workdir/allowed copy"
cp -R "$WORKFLOWS" "$dir"
printf '%s\n' '          GH: ${{ secrets.GITHUB_TOKEN }}' >>"$dir/ci.yml"
if [ -z "$(violations "$dir")" ]; then
    pass "allows GITHUB_TOKEN"
else
    fail "GITHUB_TOKEN alone was refused: $(violations "$dir" | head -1)"
fi

((failed)) && { echo "workflow policy: FAILED" >&2; exit 1; }
echo "workflow policy: every property holds and every mutation is refused"
