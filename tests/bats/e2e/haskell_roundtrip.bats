#!/usr/bin/env bats

bats_require_minimum_version 1.5.0

setup() {
    if ! command -v cabal &>/dev/null; then skip "cabal not available"; fi
    cabal update
    SPEC_DIR="${BATS_TEST_TMPDIR}/spec"
    mkdir -p "$SPEC_DIR"
    OUT_DIR="${HASKELL_ROUNDTRIP_OUT_DIR:-${BATS_TEST_TMPDIR}/out}"
    mkdir -p "$OUT_DIR"
    cat > "$SPEC_DIR/arith.plcc" << 'EOF'
token NUM '\d+'
token PLUS '\+'
skip SPACE '\s+'
%
<Program>              ::= <Expr:expr>
<Expr>                 ::= <Term:term> <ExprRest:rest>
<ExprRest:AddRest>     ::= PLUS <Term:term> <ExprRest:rest>
<ExprRest:NilRest>     ::=
<Term>                 ::= <NUM:num>
%
Haskell
Program
%%%
_run :: Program -> String
_run (Program e) = evalExpr e
%%%
Expr
%%%
evalExpr :: Expr -> String
evalExpr (Expr t r) = evalRest r (read (evalTerm t) :: Int)
%%%
ExprRest
%%%
evalRest :: ExprRest -> Int -> String
evalRest (AddRest t r) acc = evalRest r (acc + read (evalTerm t) :: Int)
evalRest NilRest acc = show acc
%%%
Term
%%%
evalTerm :: Term -> String
evalTerm (Term n) = lexeme n
%%%
EOF
}

@test "haskell pipeline: emit-build-run roundtrip" {
    SPEC_JSON="${BATS_TEST_TMPDIR}/spec.json"
    MODEL_JSON="${BATS_TEST_TMPDIR}/model.json"
    LL1_JSON="${BATS_TEST_TMPDIR}/ll1.json"

    plcc-spec "$SPEC_DIR/arith.plcc" > "$SPEC_JSON"
    plcc-model "$SPEC_JSON" > "$MODEL_JSON"
    plcc-spec "$SPEC_DIR/arith.plcc" | plcc-ll1 > "$LL1_JSON"
    plcc-haskell-emit --output="$OUT_DIR" < "$MODEL_JSON"
    plcc-haskell-build --output="$OUT_DIR"

    result=$(echo '1 + 2' \
        | plcc-tokens "$SPEC_JSON" \
        | plcc-trees --ll1="$LL1_JSON" \
        | plcc-haskell-run --output="$OUT_DIR")

    echo "$result" | grep -q '"value":"3"'
}

@test "haskell run: runtime errors are reported and the session continues" {
    RT_DIR="${BATS_TEST_TMPDIR}/rt"
    mkdir -p "$RT_DIR/out"
    cat > "$RT_DIR/rt.plcc" << 'SPEC'
token NUM '\d+'
skip SPACE '\s+'
%
<Program> ::= <NUM:num>
%
Haskell
Program
%%%
_run :: Program -> String
_run (Program n) = case lexeme n of
    "0" -> "zero: " ++ show (1 `div` (0 :: Int))
    "1" -> "one: " ++ throw (LanguageError "deliberate")
    "2" -> error ("bad: " ++ show (1 `div` (0 :: Int)))
    "3" -> error "boom"
    s   -> typeOf s

-- A name Main must not clash with.
typeOf :: String -> String
typeOf s = s
%%%
SPEC
    plcc-spec "$RT_DIR/rt.plcc" > "$RT_DIR/spec.json"
    plcc-model "$RT_DIR/spec.json" > "$RT_DIR/model.json"
    plcc-ll1 < "$RT_DIR/spec.json" > "$RT_DIR/ll1.json"
    plcc-haskell-emit --output="$RT_DIR/out" < "$RT_DIR/model.json"
    plcc-haskell-build --output="$RT_DIR/out"

    run bash -c "printf '5\n0\n1\n2\n3\n7\n' \
        | plcc-tokens '$RT_DIR/spec.json' \
        | plcc-trees --ll1='$RT_DIR/ll1.json' \
        | plcc-haskell-run --output='$RT_DIR/out'"
    [ "$status" -eq 0 ]
    records=()
    for line in "${lines[@]}"; do
        [[ "$line" == '{"kind":"ready"}' ]] || [[ "$line" != '{'* ]] || records+=("$line")
    done
    [ "${#records[@]}" -eq 6 ]
    [[ "${records[0]}" == *'"kind":"result"'* && "${records[0]}" == *'"value":"5"'* ]]
    [[ "${records[1]}" == *'"kind":"runtime_error"'* ]]
    [[ "${records[1]}" == *'"type":"ArithException"'* ]]
    [[ "${records[1]}" == *'"message":"divide by zero"'* ]]
    [[ "${records[2]}" == *'"kind":"error"'* && "${records[2]}" == *'"message":"deliberate"'* ]]
    [[ "${records[3]}" == *'"kind":"runtime_error"'* && "${records[3]}" == *'"type":"ErrorCall"'* ]]
    [[ "${records[4]}" == *'"kind":"runtime_error"'* && "${records[4]}" == *'"type":"ErrorCall"'* ]]
    [[ "${records[4]}" == *'"message":"boom"'* ]]
    [[ "${records[5]}" == *'"kind":"result"'* && "${records[5]}" == *'"value":"7"'* ]]

    # A line the interpreter cannot decode ends it with status 1.
    TREE=$(echo 5 | plcc-tokens "$RT_DIR/spec.json" | plcc-trees --ll1="$RT_DIR/ll1.json")
    run bash -c "printf 'not json\\n%s\\n' '$TREE' | plcc-haskell-run --output='$RT_DIR/out'"
    [ "$status" -eq 1 ]
    [[ "$output" == *'"kind":"specification_error"'* ]]
    [[ "$output" != *'"kind":"result"'* ]]
}
