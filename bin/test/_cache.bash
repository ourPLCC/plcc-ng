# Sourced by bin/test/*.bash scripts. Not executable.
# Provides run_cached <cache-file> <command> [args...].
#
# The command runs with `set -e` in a subshell of its own, so a runner whose
# command is a function of several steps stops at, and fails with, the first
# step that fails, whether or not the run is cached.

_cache_run() {
    ( set -e; "$@" )
}

_cache_log_event() {
    local event="$1" name="$2"
    local stats_log="${PLCC_TEST_STATS_LOG:-/tmp/plcc-test-cache-stats.log}"
    echo "[cache ${event}] ${name}" >&2
    printf '%s %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%S)" "${event}" "${name}" \
        >> "${stats_log}"
}

_cache_key() {
    local extra_args="$1"
    local head status diff untracked
    head=$(git rev-parse HEAD 2>/dev/null) || return 1
    status=$(git status --porcelain 2>/dev/null) || return 1
    diff=$(git diff HEAD 2>/dev/null) || return 1
    untracked=$(git ls-files --others --exclude-standard -z 2>/dev/null \
        | xargs -0 -I{} cat "{}" 2>/dev/null) || return 1
    printf '%s\n%s\n%s\n%s\n%s' "${head}" "${status}" "${diff}" "${untracked}" "${extra_args}" \
        | sha256sum | cut -d' ' -f1
}

run_cached() {
    local cache_file="$1"
    shift
    local name
    name=$(basename "${cache_file}" .log)
    name="${name#plcc-test-}"

    if [[ "${PLCC_NO_TEST_CACHE:-}" == "1" ]]; then
        _cache_log_event "skip" "${name}"
        _cache_run "$@"
        return
    fi

    local key
    if ! key=$(_cache_key "$*"); then
        _cache_run "$@"
        return
    fi

    local meta="${cache_file}.meta"
    if [[ -f "${cache_file}" && -f "${meta}" ]]; then
        local stored_key stored_exit
        stored_key=$(grep '^KEY=' "${meta}" 2>/dev/null | cut -d= -f2-) || true
        stored_exit=$(grep '^EXIT=' "${meta}" 2>/dev/null | cut -d= -f2-) || true
        if [[ "${stored_key}" == "${key}" && "${stored_exit}" =~ ^[0-9]+$ ]]; then
            _cache_log_event "hit" "${name}"
            cat "${cache_file}"
            exit "${stored_exit}"
        fi
    fi

    _cache_log_event "miss" "${name}"
    # Bash ignores `set -e` in anything to the left of `||` or `&&`, even in a
    # subshell that sets it again, so read the status from PIPESTATUS instead.
    local exit_code
    set +e
    _cache_run "$@" 2>&1 | tee "${cache_file}"
    exit_code="${PIPESTATUS[0]}"
    printf 'KEY=%s\nEXIT=%s\n' "${key}" "${exit_code}" > "${meta}"
    exit "${exit_code}"
}
