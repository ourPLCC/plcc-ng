#!/usr/bin/env bats

bats_require_minimum_version 1.5.0

setup() {
    FIXTURES="$(git rev-parse --show-toplevel)/tests/fixtures"
}

@test "plcc-diagram-syntax-plantuml-emit is on PATH" {
    command -v plcc-diagram-syntax-plantuml-emit
}

@test "plcc-diagram-syntax-plantuml-emit --help exits 0" {
    run plcc-diagram-syntax-plantuml-emit --help
    [ "$status" -eq 0 ]
}

@test "emitter produces @startebnf output" {
    run bash -c "plcc-spec '${FIXTURES}/arith.plcc' | plcc-diagram-syntax-plantuml-emit"
    [ "$status" -eq 0 ]
    [[ "$output" =~ "@startebnf" ]]
    [[ "$output" =~ "@endebnf" ]]
}

@test "emitter output contains grammar rule names" {
    run bash -c "plcc-spec '${FIXTURES}/arith.plcc' | plcc-diagram-syntax-plantuml-emit"
    [ "$status" -eq 0 ]
    [[ "$output" =~ "Program" ]]
    [[ "$output" =~ "Expr" ]]
    [[ "$output" =~ "Term" ]]
}

@test "emitter output contains quoted terminal" {
    run bash -c "plcc-spec '${FIXTURES}/arith.plcc' | plcc-diagram-syntax-plantuml-emit"
    [ "$status" -eq 0 ]
    [[ "$output" =~ "'PLUS'" ]]
}

@test "emitter draws a **= separator only between items" {
    cat > "${BATS_TEST_TMPDIR}/list.plcc" <<'SPEC'
skip  WHITESPACE '\s+'
token NUM        '\d+'
token COMMA      ','
%
<List>     **= <NUM> +COMMA
SPEC
    run bash -c "plcc-spec '${BATS_TEST_TMPDIR}/list.plcc' | plcc-diagram-syntax-plantuml-emit"
    [ "$status" -eq 0 ]
    [[ "$output" == *"List = [ 'NUM', { 'COMMA', 'NUM' } ] ;"* ]]
}
