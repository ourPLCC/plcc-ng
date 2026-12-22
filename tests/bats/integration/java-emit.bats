#!/usr/bin/env bats

bats_require_minimum_version 1.5.0

setup() {
    if ! command -v javac &>/dev/null; then skip "JDK not available"; fi
    FIXTURES="$(git rev-parse --show-toplevel)/tests/fixtures"
    WORK_DIR="${BATS_TEST_TMPDIR}/work"
    mkdir -p "${WORK_DIR}"
    plcc-spec "${FIXTURES}/trivial-java.plcc" \
        | plcc-model \
        | plcc-java-emit --output="${WORK_DIR}"
    plcc-java-build --output="${WORK_DIR}"
}

@test "emit produces one .java file per class" {
    [ -f "${WORK_DIR}/Program.java" ]
}

@test "emit produces Main.java" {
    [ -f "${WORK_DIR}/Main.java" ]
}

@test "emit copies runtime directory" {
    [ -f "${WORK_DIR}/runtime/Node.java" ]
    [ -f "${WORK_DIR}/runtime/Deserializer.java" ]
    ls "${WORK_DIR}/runtime/org.json"*.jar
}

@test "build produces .class files" {
    [ -f "${WORK_DIR}/Program.class" ]
    [ -f "${WORK_DIR}/Main.class" ]
}

@test "run exits 0 on valid tree JSON" {
    TREE='{"kind":"tree","rule":"Program","children":[["num",{"kind":"token","name":"NUM","lexeme":"99"}]]}'
    run bash -c "echo '${TREE}' | plcc-java-run --output='${WORK_DIR}'"
    [ "$status" -eq 0 ]
}

@test "run outputs token lexeme from default _run()" {
    TREE='{"kind":"tree","rule":"Program","children":[["num",{"kind":"token","name":"NUM","lexeme":"99"}]]}'
    run bash -c "echo '${TREE}' | plcc-java-run --output='${WORK_DIR}'"
    [[ "$output" == *"99"* ]]
}

@test "run outputs JSON result record" {
    TREE='{"kind":"tree","rule":"Program","children":[["num",{"kind":"token","name":"NUM","lexeme":"99"}]]}'
    run bash -c "echo '${TREE}' | plcc-java-run --output='${WORK_DIR}'"
    [[ "$output" == *'"kind"'* ]]
    [[ "$output" == *'"result"'* ]]
}

@test "run reports specification_error when _run() returns null" {
    NULL_DIR="${BATS_TEST_TMPDIR}/null"
    mkdir -p "${NULL_DIR}"
    cat > "${NULL_DIR}/spec.plcc" << 'SPEC'
token NUM '\d+'
skip SPACE '\s+'
%
<Program> ::= <NUM:num>
%
Java
Program
%%%
    public String _run() {
        return null;
    }
%%%
SPEC
    plcc-spec "${NULL_DIR}/spec.plcc" | plcc-model | plcc-java-emit --output="${NULL_DIR}/out"
    plcc-java-build --output="${NULL_DIR}/out"
    TREE='{"kind":"tree","rule":"Program","children":[["num",{"kind":"token","name":"NUM","lexeme":"99"}]]}'
    run bash -c "echo '${TREE}' | plcc-java-run --output='${NULL_DIR}/out'"
    [[ "$output" == *'"specification_error"'* ]]
    [[ "$output" == *'must return a string'* ]]
    [ "$status" -ne 0 ]
}

build_java_with_run_body() {
    # $1: directory; $2: Java members for Program, including _run()
    mkdir -p "$1"
    {
        printf '%s\n' "token NUM '\\d+'" "skip SPACE '\\s+'" '%' '<Program> ::= <NUM:num>' '%' 'Java' 'Program' '%%%'
        printf '%s\n' "$2"
        printf '%s\n' '%%%'
    } > "$1/spec.plcc"
    plcc-spec "$1/spec.plcc" | plcc-model | plcc-java-emit --output="$1/out"
    plcc-java-build --output="$1/out"
}

tree_for() {
    printf '{"kind":"tree","rule":"Program","children":[["num",{"kind":"token","name":"NUM","lexeme":"%s"}]]}\n' "$1"
}

@test "run reports runtime_error and continues" {
    DIR="${BATS_TEST_TMPDIR}/rt"
    build_java_with_run_body "${DIR}" '
    public String _run() {
        if (num.lexeme.equals("1")) {
            return new String(Character.toChars(-5));
        }
        return num.lexeme;
    }'
    run bash -c "{ $(declare -f tree_for); tree_for 1; tree_for 99; } | plcc-java-run --output='${DIR}/out'"
    [ "$status" -eq 0 ]
    [[ "${lines[1]}" == *'"runtime_error"'* ]]
    [[ "${lines[1]}" == *'IllegalArgumentException'* ]]
    [[ "${lines[2]}" == *'"result"'* ]]
    [[ "${lines[2]}" == *'99'* ]]
}

@test "run reports stack overflow as runtime_error and continues" {
    DIR="${BATS_TEST_TMPDIR}/so"
    build_java_with_run_body "${DIR}" '
    public String _run() {
        if (num.lexeme.equals("1")) {
            return String.valueOf(depth(100000));
        }
        return num.lexeme;
    }

    private int depth(int n) {
        return n == 0 ? 0 : 1 + depth(n - 1);
    }'
    run bash -c "{ $(declare -f tree_for); tree_for 1; tree_for 99; } | plcc-java-run --output='${DIR}/out'"
    [ "$status" -eq 0 ]
    [[ "${lines[1]}" == *'"runtime_error"'* ]]
    [[ "${lines[1]}" == *'StackOverflowError'* ]]
    [[ "${lines[2]}" == *'"result"'* ]]
    [[ "${lines[2]}" == *'99'* ]]
}

@test "full pipeline: plcc-tokens | plcc-trees | plcc-java-run" {
    SPEC_JSON="${BATS_TEST_TMPDIR}/spec.json"
    LL1_JSON="${BATS_TEST_TMPDIR}/ll1.json"
    FIXTURES="$(git rev-parse --show-toplevel)/tests/fixtures"
    plcc-spec "${FIXTURES}/trivial-java.plcc" > "${SPEC_JSON}"
    plcc-ll1 < "${SPEC_JSON}" > "${LL1_JSON}"
    run bash -c "echo '42' | plcc-tokens '${SPEC_JSON}' | plcc-trees --ll1='${LL1_JSON}' | plcc-java-run --output='${WORK_DIR}'"
    [ "$status" -eq 0 ]
    [[ "$output" == *"42"* ]]
}

@test "no-semantics grammar generates _Start.java" {
    NO_SEM_DIR="${BATS_TEST_TMPDIR}/no-sem"
    mkdir -p "${NO_SEM_DIR}"
    plcc-spec "${FIXTURES}/trivial.plcc" | plcc-model | plcc-java-emit --output="${NO_SEM_DIR}"
    [ -f "${NO_SEM_DIR}/_Start.java" ]
}

@test "no-semantics grammar: start class extends _Start" {
    NO_SEM_DIR="${BATS_TEST_TMPDIR}/no-sem"
    mkdir -p "${NO_SEM_DIR}"
    plcc-spec "${FIXTURES}/trivial.plcc" | plcc-model | plcc-java-emit --output="${NO_SEM_DIR}"
    grep 'extends _Start' "${NO_SEM_DIR}/Program.java"
}

@test "no-semantics grammar: compiles and runs on empty input" {
    NO_SEM_DIR="${BATS_TEST_TMPDIR}/no-sem"
    mkdir -p "${NO_SEM_DIR}"
    plcc-spec "${FIXTURES}/trivial.plcc" | plcc-model | plcc-java-emit --output="${NO_SEM_DIR}"
    plcc-java-build --output="${NO_SEM_DIR}"
    run bash -c "echo '' | plcc-java-run --output='${NO_SEM_DIR}'"
    [ "$status" -eq 0 ]
}
