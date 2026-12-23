#!/usr/bin/env bats

bats_require_minimum_version 1.5.0

PROJECT_ROOT="$(git rev-parse --show-toplevel)"
CACHE_HELPER="${PROJECT_ROOT}/bin/test/_cache.bash"

setup() {
    CACHE_DIR="${BATS_TEST_TMPDIR}/cache"
    mkdir -p "${CACHE_DIR}"
    CACHE_FILE="${CACHE_DIR}/plcc-test-units.log"
    export PLCC_TEST_STATS_LOG="${CACHE_DIR}/stats.log"
    DIRTY_FILE="${PROJECT_ROOT}/tmp_test_dirty_$$.txt"
    unset PLCC_NO_TEST_CACHE
}

teardown() {
    rm -f "${DIRTY_FILE}"
}

@test "cache miss: runs command and creates cache and meta files" {
    run bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo hello 2>/dev/null"
    [ "$status" -eq 0 ]
    [[ "$output" == "hello" ]]
    [ -f "${CACHE_FILE}" ]
    [ -f "${CACHE_FILE}.meta" ]
}

@test "cache miss: output is stored in cache file" {
    bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo cached-output 2>/dev/null" || true
    grep -q "cached-output" "${CACHE_FILE}"
}

@test "cache hit: replays cached output without re-running command" {
    local run_marker="${CACHE_DIR}/run-count"
    # Prime the cache
    bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' bash -c 'echo -n x >> \"${run_marker}\"; echo cached-result' 2>/dev/null" || true
    # Second run with identical arguments should hit cache, not re-run the command
    run bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' bash -c 'echo -n x >> \"${run_marker}\"; echo cached-result' 2>/dev/null"
    [ "$status" -eq 0 ]
    [[ "$output" == "cached-result" ]]
    [ "$(wc -c < "${run_marker}")" -eq 1 ]
}

@test "cache hit: replays non-zero exit code" {
    local run_marker="${CACHE_DIR}/run-count"
    bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' bash -c 'echo -n x >> \"${run_marker}\"; echo fail-output; exit 42' 2>/dev/null" || true
    run bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' bash -c 'echo -n x >> \"${run_marker}\"; echo fail-output; exit 42' 2>/dev/null"
    [ "$status" -eq 42 ]
    [ "$(wc -c < "${run_marker}")" -eq 1 ]
}

@test "cache miss: non-zero exit code is preserved" {
    run bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' bash -c 'exit 7' 2>/dev/null"
    [ "$status" -eq 7 ]
}

@test "stale cache: reruns command when git state changes" {
    # Prime the cache with a known (wrong) key
    bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo first-run 2>/dev/null" || true
    printf 'KEY=stalekey\nEXIT=0\n' > "${CACHE_FILE}.meta"
    # Next run should be a miss (stale key) and run the new command
    run bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo fresh-run 2>/dev/null"
    [[ "$output" == "fresh-run" ]]
}

@test "PLCC_NO_TEST_CACHE=1: runs command live without caching" {
    export PLCC_NO_TEST_CACHE=1
    run bash -c "export PLCC_NO_TEST_CACHE=1; source '${CACHE_HELPER}'; run_cached '${CACHE_FILE}' echo live-run 2>/dev/null"
    [ "$status" -eq 0 ]
    [[ "$output" == "live-run" ]]
    [ ! -f "${CACHE_FILE}" ]
}

@test "stats log: miss event is written" {
    bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo hello 2>/dev/null" || true
    grep -q " miss units" "${PLCC_TEST_STATS_LOG}"
}

@test "stats log: hit event is written" {
    bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo hello 2>/dev/null" || true
    bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo hello 2>/dev/null" || true
    grep -q " hit units" "${PLCC_TEST_STATS_LOG}"
}

@test "stats log: skip event is written with PLCC_NO_TEST_CACHE=1" {
    bash -c "export PLCC_NO_TEST_CACHE=1; source '${CACHE_HELPER}'; run_cached '${CACHE_FILE}' echo hello 2>/dev/null" || true
    grep -q " skip units" "${PLCC_TEST_STATS_LOG}"
}

@test "stderr: prints [cache miss] on miss" {
    run bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo hello 2>&1 >/dev/null"
    [[ "$output" == *"[cache miss] units"* ]]
}

@test "stderr: prints [cache hit] on hit" {
    bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo hello 2>/dev/null" || true
    run bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo hello 2>&1 >/dev/null"
    [[ "$output" == *"[cache hit] units"* ]]
}

@test "stderr: prints [cache skip] with PLCC_NO_TEST_CACHE=1" {
    run bash -c "export PLCC_NO_TEST_CACHE=1; source '${CACHE_HELPER}'; run_cached '${CACHE_FILE}' echo hello 2>&1 >/dev/null"
    [[ "$output" == *"[cache skip] units"* ]]
}

@test "content change on already-dirty file invalidates cache" {
    echo "version1" > "${DIRTY_FILE}"
    bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo first-run 2>/dev/null" || true
    echo "version2" > "${DIRTY_FILE}"
    run bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo second-run 2>/dev/null"
    [[ "$output" == "second-run" ]]
}

@test "different arguments produce independent cache entries (no false hit)" {
    run bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo arg-one 2>/dev/null"
    [[ "$output" == "arg-one" ]]
    run bash -c "source '${CACHE_HELPER}' && run_cached '${CACHE_FILE}' echo arg-two 2>/dev/null"
    [[ "$output" == "arg-two" ]]
}

@test "fallback: runs uncached when git is unavailable" {
    local fake_bin
    fake_bin="${BATS_TEST_TMPDIR}/fake-bin"
    mkdir -p "${fake_bin}"
    printf '#!/usr/bin/env bash\nexit 1\n' > "${fake_bin}/git"
    chmod +x "${fake_bin}/git"
    run bash -c "
        export PATH='${fake_bin}':\"${PATH}\"
        source '${CACHE_HELPER}'
        run_cached '${CACHE_FILE}' echo fallback-output 2>/dev/null
    "
    [ "$status" -eq 0 ]
    [[ "$output" == "fallback-output" ]]
    [ ! -f "${CACHE_FILE}" ]
}

# A runner passes run_cached a function that runs several steps in turn, and
# relies on `set -e` to stop at the first that fails.
STEPS='steps() { echo first; false; echo after-failure; }'

@test "cache miss: a failing step stops a multi-step command and fails the run" {
    run bash -c "set -euo pipefail; source '${CACHE_HELPER}'; ${STEPS}; run_cached '${CACHE_FILE}' steps 2>/dev/null"
    [ "$status" -ne 0 ]
    [[ "$output" == "first" ]]
}

@test "cache hit: a replayed run whose step failed also fails" {
    bash -c "set -euo pipefail; source '${CACHE_HELPER}'; ${STEPS}; run_cached '${CACHE_FILE}' steps 2>/dev/null" || true
    run bash -c "set -euo pipefail; source '${CACHE_HELPER}'; ${STEPS}; run_cached '${CACHE_FILE}' steps 2>&1"
    [ "$status" -ne 0 ]
    [[ "$output" == *"[cache hit] units"* ]]
}

@test "PLCC_NO_TEST_CACHE=1: a failing step stops a multi-step command and fails the run" {
    run bash -c "export PLCC_NO_TEST_CACHE=1; source '${CACHE_HELPER}'; ${STEPS}; run_cached '${CACHE_FILE}' steps 2>/dev/null"
    [ "$status" -ne 0 ]
    [[ "$output" == "first" ]]
}

@test "fallback: a failing step stops a multi-step command and fails the run" {
    local fake_bin
    fake_bin="${BATS_TEST_TMPDIR}/fake-bin"
    mkdir -p "${fake_bin}"
    printf '#!/usr/bin/env bash\nexit 1\n' > "${fake_bin}/git"
    chmod +x "${fake_bin}/git"
    run bash -c "
        export PATH='${fake_bin}':\"${PATH}\"
        source '${CACHE_HELPER}'
        ${STEPS}
        run_cached '${CACHE_FILE}' steps 2>/dev/null
    "
    [ "$status" -ne 0 ]
    [[ "$output" == "first" ]]
}
