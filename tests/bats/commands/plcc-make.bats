#!/usr/bin/env bats

bats_require_minimum_version 1.5.0

setup() {
    FIXTURES="$(git rev-parse --show-toplevel)/tests/fixtures"
    WORK_DIR="${BATS_TEST_TMPDIR}/work"
    mkdir -p "${WORK_DIR}"
    cd "${WORK_DIR}"
}

# ── Basic interface ────────────────────────────────────────────────────────────

@test "plcc-make is on PATH" { command -v plcc-make; }

@test "plcc-make --help exits 0" {
    run plcc-make --help
    [ "$status" -eq 0 ]
}

@test "plcc-make with no spec.plcc exits nonzero" {
    run --separate-stderr plcc-make
    [ "$status" -ne 0 ]
    [[ "$stderr" == *"spec file not found"* ]]
}

@test "plcc-make --spec with missing file exits nonzero" {
    run --separate-stderr plcc-make --spec=no-such-file.plcc
    [ "$status" -ne 0 ]
    [[ "$stderr" == *"spec file not found"* ]]
}

@test "plcc-make defaults to spec.plcc in CWD" {
    cp "${FIXTURES}/trivial.plcc" spec.plcc
    run plcc-make --through=scan
    [ "$status" -eq 0 ]
    [ -f plcc-ng/spec.json ]
}

@test "plcc-make --spec uses specified path" {
    run plcc-make --through=scan "--spec=${FIXTURES}/trivial.plcc"
    [ "$status" -eq 0 ]
    [ -f plcc-ng/spec.json ]
}

@test "plcc-make accepts -v" {
    cp "${FIXTURES}/trivial.plcc" spec.plcc
    run plcc-make -v --through=scan
    [ "$status" -eq 0 ]
}

# ── Build artifacts ────────────────────────────────────────────────────────────

@test "plcc-make full build produces spec.json ll1.json model.json" {
    cp "${FIXTURES}/trivial-python.plcc" spec.plcc
    run plcc-make
    [ "$status" -eq 0 ]
    [ -f plcc-ng/spec.json ]
    [ -f plcc-ng/ll1.json ]
    [ -f plcc-ng/model.json ]
}

@test "plcc-make full build writes .spec-hash sentinel" {
    cp "${FIXTURES}/trivial-python.plcc" spec.plcc
    run plcc-make
    [ "$status" -eq 0 ]
    [ -f "plcc-ng/.spec-hash" ]
}

@test "plcc-make --through=scan creates spec.json but not ll1.json" {
    cp "${FIXTURES}/trivial.plcc" spec.plcc
    run plcc-make --through=scan
    [ "$status" -eq 0 ]
    [ -f plcc-ng/spec.json ]
    [ ! -f plcc-ng/ll1.json ]
}

@test "plcc-make --through=parse creates spec.json and ll1.json but not model.json" {
    cp "${FIXTURES}/trivial.plcc" spec.plcc
    run plcc-make --through=parse
    [ "$status" -eq 0 ]
    [ -f plcc-ng/spec.json ]
    [ -f plcc-ng/ll1.json ]
    [ ! -f plcc-ng/model.json ]
}

# ── Staleness: fast path ───────────────────────────────────────────────────────

@test "plcc-make does not rebuild when spec is unchanged" {
    cp "${FIXTURES}/trivial.plcc" spec.plcc
    plcc-make --through=parse
    rm plcc-ng/ll1.json          # manually remove artifact
    plcc-make --through=parse  # spec unchanged → fast path
    [ ! -f plcc-ng/ll1.json ]    # not rebuilt confirms fast path taken
}

@test "plcc-make --through=all fast-paths when all-level sentinel present" {
    cp "${FIXTURES}/trivial-python.plcc" spec.plcc
    plcc-make
    rm plcc-ng/ll1.json          # manually corrupt plcc-ng/
    plcc-make                  # spec unchanged, sentinel at 'all' level → fast path
    [ ! -f plcc-ng/ll1.json ]    # not rebuilt confirms fast path taken
}

# ── Staleness: slow path ───────────────────────────────────────────────────────

@test "plcc-make rebuilds when spec changes" {
    cp "${FIXTURES}/trivial.plcc" spec.plcc
    plcc-make --through=scan
    first_spec=$(cat plcc-ng/spec.json)

    cp "${FIXTURES}/trivial-python.plcc" spec.plcc  # different spec
    plcc-make --through=scan
    second_spec=$(cat plcc-ng/spec.json)

    [ "$first_spec" != "$second_spec" ]
}

@test "plcc-make rebuilds when the PLCC-ng version changes" {
    cp "${FIXTURES}/trivial-python.plcc" spec.plcc
    plcc-make
    python3 -c '
import json, pathlib
p = pathlib.Path("plcc-ng/.spec-hash")
s = json.loads(p.read_text())
s["version"] = "0.0.0-not-the-installed-version"
p.write_text(json.dumps(s))
'
    rm plcc-ng/ll1.json          # removed artifact must come back

    plcc-make                    # spec unchanged, version differs → slow path
    [ -f plcc-ng/ll1.json ]      # rebuilt confirms slow path taken
}

@test "plcc-make rebuilds when the sentinel predates version tracking" {
    cp "${FIXTURES}/trivial-python.plcc" spec.plcc
    plcc-make
    python3 -c '
import json, pathlib
p = pathlib.Path("plcc-ng/.spec-hash")
s = json.loads(p.read_text())
s.pop("version", None)           # a sentinel written before issue #175
p.write_text(json.dumps(s))
'
    rm plcc-ng/ll1.json

    plcc-make                    # spec unchanged, no version → slow path
    [ -f plcc-ng/ll1.json ]
}

@test "plcc-make --through=scan then --through=all completes full build" {
    cp "${FIXTURES}/trivial.plcc" spec.plcc
    plcc-make --through=scan
    [ ! -f plcc-ng/ll1.json ]

    plcc-make  # spec unchanged but level insufficient (scan < all)
    [ -f plcc-ng/ll1.json ]
}

@test "plcc-make --through=all then --through=scan fast-paths" {
    cp "${FIXTURES}/trivial.plcc" spec.plcc
    plcc-make
    rm plcc-ng/ll1.json
    plcc-make --through=scan  # all >= scan → fast path
    [ ! -f plcc-ng/ll1.json ]   # not rebuilt confirms fast path
}

# ── Staleness: failure handling ────────────────────────────────────────────────

@test "plcc-make deletes sentinel when plcc-spec fails" {
    cp "${FIXTURES}/trivial-python.plcc" spec.plcc
    plcc-make
    [ -f "plcc-ng/.spec-hash" ]

    printf 'token BAD @@@\n' > spec.plcc  # syntax error
    run plcc-make
    [ "$status" -ne 0 ]
    [ ! -f "plcc-ng/.spec-hash" ]
}

@test "plcc-make re-fails on repeated call with broken spec" {
    printf 'token BAD @@@\n' > spec.plcc
    run plcc-make
    [ "$status" -ne 0 ]
    run plcc-make
    [ "$status" -ne 0 ]
}

@test "plcc-make rebuilds after broken spec is fixed" {
    cp "${FIXTURES}/trivial.plcc" spec.plcc
    plcc-make --through=scan

    printf 'token BAD @@@\n' > spec.plcc
    run plcc-make --through=scan
    [ "$status" -ne 0 ]

    cp "${FIXTURES}/trivial-python.plcc" spec.plcc
    run plcc-make --through=scan
    [ "$status" -eq 0 ]
    [ -f plcc-ng/spec.json ]
}

# ── Partial specs ──────────────────────────────────────────────────────────────

@test "plcc-make --through=scan succeeds with lexical-only spec" {
    cp "${FIXTURES}/lexical-only.plcc" spec.plcc
    run plcc-make --through=scan
    [ "$status" -eq 0 ]
    [ -f plcc-ng/spec.json ]
}

@test "plcc-make --through=parse succeeds with lexical-only spec" {
    cp "${FIXTURES}/lexical-only.plcc" spec.plcc
    run plcc-make --through=parse
    [ "$status" -eq 0 ]
    [ -f plcc-ng/ll1.json ]
}

@test "plcc-make full build succeeds with lexical+syntactic spec and no semantics" {
    cp "${FIXTURES}/trivial.plcc" spec.plcc
    run plcc-make
    [ "$status" -eq 0 ]
    [ -f plcc-ng/ll1.json ]
    [ -f plcc-ng/model.json ]
}

# ── Sticky spec ────────────────────────────────────────────────────────────────

@test "plcc-make writes plcc-ng/.spec after successful build" {
    cp "${FIXTURES}/trivial.plcc" spec.plcc
    plcc-make --through=scan
    [ -f "plcc-ng/.spec" ]
    [[ "$(cat plcc-ng/.spec)" == "spec.plcc" ]]
}

@test "plcc-make with --spec writes that path to plcc-ng/.spec" {
    run plcc-make --through=scan "--spec=${FIXTURES}/trivial.plcc"
    [ "$status" -eq 0 ]
    [[ "$(cat plcc-ng/.spec)" == "${FIXTURES}/trivial.plcc" ]]
}

@test "plcc-make without --spec uses stored spec" {
    # Build from an absolute path spec, then invoke plcc-make with no args
    # → should use stored path, not look for spec.plcc in CWD
    run plcc-make --through=scan "--spec=${FIXTURES}/trivial.plcc"
    [ "$status" -eq 0 ]
    [[ "$(cat plcc-ng/.spec)" == "${FIXTURES}/trivial.plcc" ]]
    # Now run with no --spec from a dir with no spec.plcc
    run --separate-stderr plcc-make --through=scan
    [ "$status" -eq 0 ]
    [[ "$(cat plcc-ng/.spec)" == "${FIXTURES}/trivial.plcc" ]]
}

@test "plcc-make with --spec differing from stored wipes build" {
    cp "${FIXTURES}/trivial.plcc" spec.plcc
    plcc-make --through=scan
    cp "${FIXTURES}/trivial-python.plcc" other.plcc
    plcc-make --through=scan --spec=other.plcc
    # plcc-ng/ was wiped and rebuilt from other.plcc
    [[ "$(cat plcc-ng/.spec)" == "other.plcc" ]]
}

@test "plcc-make stored spec missing gives error to stderr with hint" {
    mkdir -p plcc-ng
    echo "ghost.plcc" > plcc-ng/.spec
    run --separate-stderr plcc-make
    [ "$status" -ne 0 ]
    [[ "$stderr" == *"spec file not found"* ]]
    [[ "$stderr" == *"ghost.plcc"* ]]
    [[ "$stderr" == *"--spec"* ]]
}

@test "plcc-make no plcc-ng/.spec no --spec falls back to spec.plcc" {
    run --separate-stderr plcc-make
    [ "$status" -ne 0 ]
    [[ "$stderr" == *"spec.plcc"* ]]
}

@test "plcc-make writes plcc-ng/.spec even when plcc-spec fails" {
    printf 'token BAD @@@\n' > bad.plcc
    run plcc-make --spec=bad.plcc
    [ "$status" -ne 0 ]
    [ -f "plcc-ng/.spec" ]
    [[ "$(cat plcc-ng/.spec)" == "bad.plcc" ]]
}

# ── Unknown hook names ─────────────────────────────────────────────────────────

@test "plcc-make rejects an unknown hook name on any class and shows the line" {
    cat > spec.plcc <<'SPEC'
token NUM '\d+'
%
<Prog> ::= <NUM>
%
Python
Prog:imprt
%%%
import re
%%%
Helper:foo
%%%
x = 1
%%%
SPEC
    run --separate-stderr plcc-make
    [ "$status" -ne 0 ]
    [[ "$stderr" == *"spec.plcc:6:6"* ]]
    [[ "$stderr" == *"Prog:imprt"* ]]
    [[ "$stderr" == *"unknown hook 'imprt'"* ]]
    [[ "$stderr" == *"Helper:foo"* ]]
    [[ "$stderr" == *"unknown hook 'foo'"* ]]
    [ ! -e plcc-ng/Python ]
}

# ── Code blocks outside the semantic section ───────────────────────────────────

assert_misplaced_block_at() {
    [ "$status" -ne 0 ]
    [[ "$stderr" == *"spec.plcc:$1:1: error: code blocks"* ]]
    [[ "$stderr" == *"belong in the semantic section"* ]]
    [[ "$stderr" != *"Traceback"* ]]
}

@test "plcc-make rejects a code block in the lexical section" {
    printf '%s\n' "token A 'a'" '%%%' 'hi' '%%%' '%' '<p> ::= A' > spec.plcc
    run --separate-stderr plcc-make
    assert_misplaced_block_at 2
}

@test "plcc-make rejects a code block in the syntactic section" {
    printf '%s\n' "token A 'a'" '%' '<p> ::= A' '%%%' 'hi' '%%%' > spec.plcc
    run --separate-stderr plcc-make
    assert_misplaced_block_at 4
}

@test "plcc-make rejects a code block that starts the syntactic section" {
    printf '%s\n' "token A 'a'" '%' '%%%' 'hi' '%%%' '<p> ::= A' > spec.plcc
    run --separate-stderr plcc-make
    assert_misplaced_block_at 3
}
