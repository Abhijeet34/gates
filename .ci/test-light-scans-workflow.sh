#!/usr/bin/env bash
# Holds .github/workflows/shared-light-scans.yml, the one-job fold of three
# shared workflows, to the workflows it folds, so a caller that moves to it
# loses no check and a later change to one of them cannot leave the fold behind.
#
#   .ci/test-light-scans-workflow.sh [fold]
#
# A file argument is checked in place of the fold, against this tree's sources;
# .ci/gate-registry.toml proves the gate on one.
#
# The properties, each read from the workflow files rather than restated here:
#   1. the fold's bootstrap (the gates checkout and the lock step) is each
#      source's, and its caller checkout is as shallow as theirs,
#   2. every step a source runs after its lock step is in the fold with the
#      same command and environment, in the source's order, and the fold runs
#      nothing else,
#   3. every scan runs once the lock is resolved, whatever an earlier scan did,
#      so one red scan never hides another's finding,
#   4. the fold's token permissions are exactly the sources' union, and its
#      inputs exactly shared-dependency-advisories.yml's, so no input can name a
#      scanner and a caller's advisory policy carries over unchanged,
#   5. each of those, broken in a copy of the fold, is reported - a property
#      with no such case is a property nothing measures.

set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1

FOLD=${1:-.github/workflows/shared-light-scans.yml}
SOURCES=(
    .github/workflows/shared-dependency-advisories.yml
    .github/workflows/shared-instruction-truth.yml
    .github/workflows/shared-watermark-scan.yml
)
ADVISORIES=${SOURCES[0]}
LOCK_STEP='Resolve the locked gates commit'
GATES_CHECKOUT='select(.with.repository == "${{ job.workflow_repository }}")'

command -v yq >/dev/null 2>&1 || {
    echo "test-light-scans-workflow: yq is not installed (brew install yq)" >&2
    exit 2
}
for f in "$FOLD" "${SOURCES[@]}"; do
    [ -r "$f" ] || { echo "test-light-scans-workflow: cannot read $f" >&2; exit 2; }
done

workdir=$(mktemp -d) || exit 2
trap 'rm -rf "$workdir"' EXIT
failed=0
pass() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; failed=1; }

# Each source has one job; its steps, as compact JSON.
steps() { yq -o=json -I=0 '.jobs[].steps' "$1"; }
# The steps after the lock step, as {run, env} lines, the part that is the gate.
gate_steps() { # <workflow>
    yq -o=json -I=0 ".jobs[].steps as \$s | (\$s | to_entries | .[] | select(.value.name == \"$LOCK_STEP\") | .key) as \$i
        | \$s[\$i + 1:][] | {\"run\": .run, \"env\": .env}" "$1"
}

# Prints one line per broken property of <fold>; prints nothing when it holds.
violations() { # <fold>
    local fold=$1 src want got lock_if
    [ "$(yq '.jobs | length' "$fold")" = 1 ] || echo "the fold has more than one job"

    for src in "${SOURCES[@]}"; do
        for q in "$GATES_CHECKOUT" "select(.name == \"$LOCK_STEP\") | {\"env\": .env, \"run\": .run}"; do
            want=$(steps "$src" | yq -p=json -o=json -I=0 ".[] | $q")
            got=$(steps "$fold" | yq -p=json -o=json -I=0 ".[] | $q")
            [ -n "$want" ] && [ "$want" = "$got" ] || echo "bootstrap step differs from $src: $q"
        done
        want=$(yq '.jobs[].steps[0].with."fetch-depth" // 1' "$src")
        got=$(yq '.jobs[].steps[0].with."fetch-depth" // 1' "$fold")
        [ "$want" = "$got" ] || echo "caller checkout fetch-depth $got, $src uses $want"
    done

    # The sources' gate steps, concatenated in order, are the fold's.
    want=$(for src in "${SOURCES[@]}"; do gate_steps "$src"; done)
    got=$(gate_steps "$fold")
    [ -n "$want" ] && [ "$want" = "$got" ] \
        || echo "the fold's steps after the lock step are not the sources' in order: $(diff <(printf '%s\n' "$want") <(printf '%s\n' "$got") | grep '^[<>]' | head -3 | tr '\n' ' ')"

    # No scan step may depend on an earlier scan's success: each runs unless the
    # run is cancelled, gated only on the lock or on the install its scan needs.
    lock_if="\${{ !cancelled() && steps.lock.outcome == 'success' }}"
    [ "$(yq ".jobs[].steps[] | select(.name == \"$LOCK_STEP\") | .id" "$fold")" = lock ] \
        || echo "the lock step has no id lock, so no step can wait on it"
    while IFS=$'\t' read -r name cond; do
        case "$cond" in
            "$lock_if") ;;
            "\${{ !cancelled() && steps."*".outcome == 'success' }}")
                local dep=${cond#*steps.}
                dep=${dep%%.outcome*}
                [ "$(yq ".jobs[].steps[] | select(.id == \"$dep\") | .if" "$fold")" = "$lock_if" ] \
                    || echo "step '$name' waits on '$dep', which is not gated on the lock alone"
                ;;
            *) echo "step '$name' runs under '$cond', so an earlier failure can skip it" ;;
        esac
    done < <(yq ".jobs[].steps as \$s | (\$s | to_entries | .[] | select(.value.name == \"$LOCK_STEP\") | .key) as \$i
        | \$s[\$i + 1:][] | [.name, (.if // \"(none)\")] | @tsv" "$fold")

    want=$(for src in "${SOURCES[@]}"; do yq -o=json -I=0 '.jobs[].permissions // .permissions | to_entries[]' "$src"; done | sort -u)
    got=$(yq -o=json -I=0 '.jobs[].permissions | to_entries[]' "$fold" | sort -u)
    [ "$want" = "$got" ] || echo "job permissions are not the sources' union: $(printf '%s' "$got" | tr '\n' ' ')"
    want=$(yq -o=json -I=0 '.permissions' "$ADVISORIES")
    got=$(yq -o=json -I=0 '.permissions' "$fold")
    [ "$want" = "$got" ] || echo "workflow permissions $got, not $want"

    want=$(yq -o=json -I=0 '.on.workflow_call.inputs | with_entries(.value |= del(.description))' "$ADVISORIES")
    got=$(yq -o=json -I=0 '.on.workflow_call.inputs | with_entries(.value |= del(.description))' "$fold")
    [ "$want" = "$got" ] || echo "inputs $got, not shared-dependency-advisories.yml's $want"

    [ "$(yq '.jobs[]."timeout-minutes" // ""' "$fold")" != "" ] || echo "the job has no timeout-minutes"
}

found=$(violations "$FOLD")
if [ -z "$found" ]; then
    pass "$FOLD runs each source's bootstrap and gate steps, every scan past an earlier failure, with their permissions and inputs"
else
    fail "$FOLD drifted from its sources:"
    printf '%s\n' "$found" | sed 's/^/     /'
fi

# --- 5. each property, broken in a copy, is reported ---------------------------
mutate() { # <label> <yq update expression>
    local copy="$workdir/fold.yml"
    yq "$2" "$FOLD" >"$copy" || { fail "mutation '$1' did not apply"; return; }
    if cmp -s "$copy" "$FOLD"; then
        fail "mutation '$1' changed nothing - the step it targets has moved"
    elif [ -n "$(violations "$copy")" ]; then
        pass "a fold that $1 is reported"
    else
        fail "a fold that $1 passed"
    fi
}

mutate "drops a scan step" 'del(.jobs[].steps[] | select(.name == "Watermark scan"))'
mutate "changes a scan's command" '(.jobs[].steps[] | select(.name == "Every instruction file is within its size limit") | .run) = "true"'
mutate "drops a scan's environment variable" 'del(.jobs[].steps[] | select(.name == "Dependency advisories") | .env.DEFERRALS_PATH)'
mutate "reorders the scans" '.jobs[].steps |= (.[0:3] + [.[4], .[3]] + .[5:])'
mutate "adds a step" '.jobs[].steps += [{"run": "true"}]'
mutate "runs a scan only after earlier success" '(.jobs[].steps[] | select(.name == "Every backticked path in the instruction files resolves") | .if) = "${{ success() }}"'
mutate "gates the install on a scan" '(.jobs[].steps[] | select(.id == "inspector") | .if) = "${{ !cancelled() && steps.lock.outcome == '"'"'success'"'"' && success() }}"'
mutate "loses the lock step's id" 'del(.jobs[].steps[] | select(.name == "Resolve the locked gates commit") | .id)'
mutate "checks gates out at the caller's ref" '(.jobs[].steps[] | select(.with.path == ".gates") | .with.ref) = "${{ github.sha }}"'
mutate "changes the lock step" '(.jobs[].steps[] | select(.name == "Resolve the locked gates commit") | .env.BASE_SHA) = ""'
mutate "drops vulnerability-alerts" 'del(.jobs[].permissions."vulnerability-alerts")'
mutate "widens a permission" '.jobs[].permissions.contents = "write"'
mutate "adds an input" '.on.workflow_call.inputs.scanner = {"type": "string"}'
mutate "changes the severity default" '.on.workflow_call.inputs.severity_floor.default = "critical"'
mutate "fetches the caller's history" '.jobs[].steps[0].with."fetch-depth" = 0'
mutate "drops the timeout" 'del(.jobs[]."timeout-minutes")'

if [ "$failed" -ne 0 ]; then
    echo "test-light-scans-workflow: FAILED" >&2
    exit 1
fi
echo "ok shared-light-scans.yml runs what its three sources run"
