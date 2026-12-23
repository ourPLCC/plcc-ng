#!/usr/bin/env bats

bats_require_minimum_version 1.5.0

# functional.bash and all.bash run other scripts in turn. Each test copies one
# of them beside stand-ins for the scripts it runs, makes the first stand-in
# fail, and checks that the runner fails and runs nothing after it.
#
# The runners write their cache to fixed paths in /tmp, so these tests run them
# uncached. cache.bats covers how run_cached handles a failing step.

PROJECT_ROOT="$(git rev-parse --show-toplevel)"

setup() {
    SANDBOX="${BATS_TEST_TMPDIR}/sandbox"
    mkdir -p "${SANDBOX}/bin/test" "${SANDBOX}/bin/install" "${SANDBOX}/fake-bin"
    cp "${PROJECT_ROOT}/bin/test/_cache.bash" "${SANDBOX}/bin/test/"
    RAN="${BATS_TEST_TMPDIR}/ran"
    export PLCC_NO_TEST_CACHE=1
    export PLCC_TEST_STATS_LOG="${BATS_TEST_TMPDIR}/stats.log"
    stand_in "${SANDBOX}/bin/install/pdm.bash" 0
    stand_in "${SANDBOX}/bin/install/bats.bash" 0
    stand_in "${SANDBOX}/fake-bin/pdm" 0
}

# stand_in <path> <exit-status>: a script that records that it ran, then exits.
stand_in() {
    printf '#!/usr/bin/env bash\necho "%s" >> "%s"\nexit %s\n' \
        "$(basename "$1")" "${RAN}" "$2" > "$1"
    chmod +x "$1"
}

run_runner() {
    cp "${PROJECT_ROOT}/bin/test/$1" "${SANDBOX}/bin/test/"
    cd "${SANDBOX}"
    run env PATH="${SANDBOX}/fake-bin:${PATH}" "${SANDBOX}/bin/test/$1"
}

@test "functional.bash fails, and stops, when its first tier fails" {
    stand_in "${SANDBOX}/bin/test/units.bash" 1
    for tier in commands integration e2e docs; do
        stand_in "${SANDBOX}/bin/test/${tier}.bash" 0
    done
    run_runner functional.bash
    [ "$status" -ne 0 ]
    [ "$(tail -n 1 "${RAN}")" == "units.bash" ]
}

@test "all.bash fails, and stops, when its first script fails" {
    stand_in "${SANDBOX}/bin/test/functional.bash" 1
    stand_in "${SANDBOX}/bin/test/e2e_haskell_roundtrip.bash" 0
    stand_in "${SANDBOX}/bin/test/packaging.bash" 0
    run_runner all.bash
    [ "$status" -ne 0 ]
    [ "$(cat "${RAN}")" == "functional.bash" ]
}
