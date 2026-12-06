#!/usr/bin/env bash
# Every suite `.ci/check.sh` declares must run in the CI workflow.
#
# The mechanical form of a prose rule that failed in the repository these gates
# came from: two test files worth 190 assertions that no suite, workflow step or
# gate entry ever reached. A prose rule cannot enumerate; this can.
#
# Until 2026-12-07 it also held `.no-mistakes.yaml`, the local pipeline's lint
# list, to naming every suite it skipped; that pipeline was retired that day and
# the file with it, so CI is the one tier left to check.
#
# Kept grep-shaped and dependency-free so it can live in `check_shell` beside
# the cheap guards: two small files, no yq, no network, no $HOME.

set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1

CHECK=.ci/check.sh
CI=.github/workflows/ci.yml

rc=0
fail() {
    printf '\033[31mFAIL\033[0m %s\n' "$1" >&2
    rc=1
}

# The `case` arm in run_suite() is the declaration of what suites exist. Read it
# rather than a hand-kept list, so a new suite is covered the moment it is added.
declared_suites() {
    sed -n 's/^ *\(\([a-z-]* | \)*[a-z-]*\)) run "\$1" "check_\$1" ;;$/\1/p' "$1" | tr -d ' ' | tr '|' '\n'
}

# Every suite named by a `run: .ci/check.sh ...` step in the CI workflow.
ci_suites() {
    sed -n 's/^ *- run: \.ci\/check\.sh \(.*\)$/\1/p' "$1" | tr ' ' '\n'
}

# Prints its own failures; returns nonzero if the assertion fired, which is what
# the mutation case below reads.
assert_coverage() {
    local check=$1 ci=$2 label=$3 sub=0
    local declared ci_run suite

    declared=$(declared_suites "$check")
    ci_run=$(ci_suites "$ci")

    [[ -n $declared && -n $ci_run ]] || {
        printf '%s: parsed nothing (declared=%d ci=%d)\n' \
            "$label" "$(wc -w <<<"$declared")" "$(wc -w <<<"$ci_run")" >&2
        return 1
    }

    while read -r suite; do
        [[ -n $suite ]] || continue
        if ! grep -qxF "$suite" <<<"$ci_run"; then
            printf '%s: suite `%s` is declared in %s and never run by %s\n' \
                "$label" "$suite" "$check" "$ci" >&2
            sub=1
        fi
    done <<<"$declared"

    return $sub
}

assert_coverage "$CHECK" "$CI" 'live' || fail 'suite coverage'

# The assertion has to be able to fail, so it is shown refusing a one-line
# mutation of the live file. Same shape as
# evals/scrape-baseline/harness/test_golden_coverage.py: break one declaration,
# re-grade, and fail if the verdict does not move.
workdir=$(mktemp -d)
trap 'rm -rf "$workdir"' EXIT

# An extra declared suite that nothing runs - the 2026-08-14 defect, injected.
sed 's/^\( *shell | python.*\)$/        zzfake) run "$1" "check_$1" ;;\n\1/' "$CHECK" >"$workdir/check-unrun.sh"
grep -q 'zzfake' "$workdir/check-unrun.sh" || fail 'mutation did not apply'
if assert_coverage "$workdir/check-unrun.sh" "$CI" 'mutation:unrun-suite' 2>/dev/null; then
    fail 'an unrun suite did not fail the check'
fi

((rc)) || printf 'suite coverage: %s suites, all run in CI\n' "$(declared_suites "$CHECK" | grep -c .)"
exit $rc
