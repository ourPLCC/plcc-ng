#!/usr/bin/env bats

bats_require_minimum_version 1.5.0

setup() {
    FIXTURES="$(git rev-parse --show-toplevel)/tests/fixtures"
    WORK_DIR="${BATS_TEST_TMPDIR}/work"
    mkdir -p "${WORK_DIR}"
    cd "${WORK_DIR}"
    cp "${FIXTURES}/trivial-python.plcc" spec.plcc
}

@test "plcc-rep is on PATH" { command -v plcc-rep; }

@test "plcc-rep --help exits 0" {
    run plcc-rep --help
    [ "$status" -eq 0 ]
}

@test "plcc-rep evaluates with Python language" {
    run --separate-stderr bash -c "echo '42' | plcc-rep"
    [ "$status" -eq 0 ]
    [[ "${lines[-1]}" == "42" ]]
}

@test "plcc-rep rejects unrecognized argument" {
    run --separate-stderr bash -c "echo '42' | plcc-rep --tool=nonexistent"
    [ "$status" -ne 0 ]
}

@test "plcc-rep accepts -v" {
    run --separate-stderr bash -c "echo '42' | plcc-rep -v"
    [ "$status" -eq 0 ]
}

@test "plcc-rep reports spec file error from plcc-make" {
    run --separate-stderr bash -c "cd '${WORK_DIR}' && rm spec.plcc && plcc-rep"
    [[ "$stderr" == *"spec file not found"* ]]
}

@test "plcc-rep --spec uses specified spec" {
    run --separate-stderr bash -c "echo '42' | plcc-rep --spec='${FIXTURES}/trivial-python.plcc'"
    [ "$status" -eq 0 ]
    [[ "${lines[-1]}" == "42" ]]
}

@test "plcc-rep rebuilds when spec changes" {
    echo '42' | plcc-rep > /dev/null 2>&1  # prime build
    cp "${FIXTURES}/trivial-python.plcc" spec.plcc  # same spec, re-copy (triggers rebuild if hash changes)
    run --separate-stderr bash -c "echo '42' | plcc-rep"
    [ "$status" -eq 0 ]
    [[ "${lines[-1]}" == "42" ]]
}

@test "plcc-rep exits nonzero when spec has syntax error" {
    printf 'token BAD @@@\n' > spec.plcc
    run --separate-stderr bash -c "echo '42' | plcc-rep"
    [ "$status" -ne 0 ]
}

@test "plcc-rep exits nonzero when spec has no semantics" {
    cp "${FIXTURES}/trivial.plcc" spec.plcc
    run --separate-stderr bash -c "echo '42' | plcc-rep"
    [ "$status" -ne 0 ]
    [[ "$stderr" == *"no semantic section"* ]]
}

@test "plcc-rep pipe with two sentences evaluates both" {
    run --separate-stderr bash -c "printf '3\n4\n' | plcc-rep"
    [ "$status" -eq 0 ]
    [[ "${lines[0]}" == "3" ]]
    [[ "${lines[1]}" == "4" ]]
}

@test "plcc-rep continues after a runtime error" {
    cat > rt.plcc << 'SPEC'
token NUM '-?\d+'
skip WS '\s+'
%
<Program> ::= <NUM:num>
%
Python
Program
%%%
def _run(self):
    n = int(self.num.lexeme)
    if n < 0:
        return chr(n)
    if n == 1000:
        return str(self._depth(100000))
    return str(n)

def _depth(self, n):
    return 0 if n == 0 else 1 + self._depth(n - 1)
%%%
SPEC
    run --separate-stderr bash -c "printf '1\n-5\n1000\n2\n' | plcc-rep -s rt.plcc"
    [ "$status" -eq 0 ]
    [ "${#lines[@]}" -eq 4 ]
    [ "${lines[0]}" = "1" ]
    [ "${lines[1]}" = "Runtime error: ValueError: chr() arg not in range(0x110000)" ]
    [[ "${lines[2]}" == "Runtime error: RecursionError: maximum recursion depth exceeded"* ]]
    [ "${lines[3]}" = "2" ]
    [[ "$output" != *"Fix the errors"* ]]
    [[ "$stderr" != *"Fix the errors"* ]]
}

@test "plcc-rep names the source file in parse errors" {
    echo '@' > input
    run plcc-rep input
    [[ "$output" == *" input:1:1: error:"* ]]
}

@test "plcc-rep reports stdin parse errors as '-'" {
    run bash -c "echo '@' | plcc-rep"
    [[ "$output" == *" -:1:1: error:"* ]]
}

@test "plcc-rep shows Python output that lacks a trailing newline" {
    cat > partial.plcc <<'SPEC'
token NUM '\d+'
skip WS '\s+'
%
<Program> ::= <NUM:num>
%
Python
Program
%%%
def _run(self):
    print("7", end="")
    return "42"
%%%
SPEC
    run --separate-stderr bash -c "printf '1\n2\n' | timeout 30 plcc-rep -s partial.plcc"
    [ "$status" -eq 0 ]
    [ "$output" = $'7\n42\n7\n42' ]
}

@test "plcc-rep shows JavaScript output that lacks a trailing newline" {
    cat > partial.plcc <<'SPEC'
token NUM '\d+'
skip WS '\s+'
%
<Program> ::= <NUM:num>
%
JavaScript
Program
%%%
_run() {
    process.stdout.write("7");
    return "42";
}
%%%
SPEC
    run --separate-stderr bash -c "printf '1\n2\n' | timeout 30 plcc-rep -s partial.plcc"
    [ "$status" -eq 0 ]
    [ "$output" = $'7\n42\n7\n42' ]
}
