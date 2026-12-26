import io
import json
import os
import signal
import subprocess
import sys
import time

import pytest
from docopt import DocoptExit

from .emit import main as run_main


def _minimal_model():
    return {
        "start": "program",
        "classes": [
            {"name": "Program", "abstract": False, "extends": None,
             "fields": [], "rule_name": "program"},
        ],
        "semantic_sections": [],
    }


def _arith_model():
    return {
        "start": "program",
        "classes": [
            {"name": "Program", "abstract": False, "extends": None,
             "rule_name": "program",
             "fields": [{"name": "expr", "type": "Expr"}]},
            {"name": "Expr", "abstract": False, "extends": None,
             "rule_name": "Expr",
             "fields": [{"name": "term", "type": "Term"}, {"name": "rest", "type": "ExprRest"}]},
            {"name": "ExprRest", "abstract": True, "extends": None,
             "rule_name": "ExprRest", "fields": []},
            {"name": "AddRest", "abstract": False, "extends": "ExprRest",
             "rule_name": "ExprRest",
             "fields": [{"name": "term", "type": "Term"}, {"name": "rest", "type": "ExprRest"}]},
            {"name": "NilRest", "abstract": False, "extends": "ExprRest",
             "rule_name": "ExprRest", "fields": []},
            {"name": "Term", "abstract": False, "extends": None,
             "rule_name": "Term",
             "fields": [{"name": "num", "type": "Token"}]},
        ],
        "semantic_sections": [
            {
                "language": "javascript",
                "fragments": [
                    {"class_name": "Program", "kind": "body",
                     "body": "_run() {\n    return String(this.expr.eval());\n}"},
                    {"class_name": "AddRest", "kind": "body",
                     "body": "eval(acc) {\n    return this.rest.eval(acc + this.term.eval());\n}"},
                    {"class_name": "NilRest", "kind": "body",
                     "body": "eval(acc) {\n    return acc;\n}"},
                    {"class_name": "Term", "kind": "body",
                     "body": "eval() {\n    return parseInt(this.num.lexeme);\n}"},
                    {"class_name": "Expr", "kind": "body",
                     "body": "eval() {\n    return this.rest.eval(this.term.eval());\n}"},
                ]
            }
        ]
    }


def test_no_args_prints_usage():
    with pytest.raises((DocoptExit, SystemExit)):
        run_main([])


def test_emit_generates_start_js(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_minimal_model())))
    run_main([f'--output={tmp_path}'])
    assert (tmp_path / '_Start.js').exists()


def test_start_class_extends_start(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_minimal_model())))
    run_main([f'--output={tmp_path}'])
    content = (tmp_path / 'Program.js').read_text()
    assert "require('./_Start')" in content
    assert 'class Program extends _Start' in content


def test_start_class_with_explicit_parent_does_not_get_start(tmp_path, monkeypatch):
    model = _minimal_model()
    model['classes'][0]['extends'] = 'SomeBase'
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    content = (tmp_path / 'Program.js').read_text()
    assert '_Start' not in content


def test_non_start_class_does_not_extend_start(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    content = (tmp_path / 'Term.js').read_text()
    assert '_Start' not in content


def test_emit_produces_one_js_file_per_class(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    for name in ["Program", "Expr", "ExprRest", "AddRest", "NilRest", "Term"]:
        assert (tmp_path / f'{name}.js').exists(), f'{name}.js missing'


def test_emit_produces_main_js(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    assert (tmp_path / 'main.js').exists()


def test_emit_copies_runtime_directory(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_minimal_model())))
    run_main([f'--output={tmp_path}'])
    assert (tmp_path / 'runtime' / 'base.js').exists()
    assert (tmp_path / 'runtime' / 'registry.js').exists()
    assert (tmp_path / 'runtime' / 'deserialize.js').exists()
    assert not (tmp_path / 'runtime' / 'base_test.py').exists()


def test_emit_class_file_imports_language_error(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_minimal_model())))
    run_main([f'--output={tmp_path}'])
    program_js = (tmp_path / 'Program.js').read_text()
    assert "{ Node, Token, LanguageError } = require('./runtime/base')" in program_js


def test_emit_rejects_field_name_colliding_with_reserved_word(tmp_path, monkeypatch, capsys):
    model = _minimal_model()
    model['classes'][0]['fields'] = [{"name": "var", "type": "Token"}]
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    with pytest.raises(SystemExit) as exc_info:
        run_main([f'--output={tmp_path}'])
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert 'plcc-javascript-emit: error:' in captured.err
    assert "field 'var'" in captured.err
    assert list(tmp_path.iterdir()) == []


def test_emit_rejects_eval_as_field_name(tmp_path, monkeypatch, capsys):
    model = _minimal_model()
    model['classes'][0]['fields'] = [{"name": "eval", "type": "Token"}]
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    with pytest.raises(SystemExit) as exc_info:
        run_main([f'--output={tmp_path}'])
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert 'plcc-javascript-emit: error:' in captured.err
    assert "field 'eval'" in captured.err
    assert list(tmp_path.iterdir()) == []


def test_concrete_class_has_rule_name_and_fields(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    content = (tmp_path / 'Term.js').read_text()
    assert '_RULE_NAME' in content
    assert '_FIELDS' in content
    assert 'constructor' in content


def test_abstract_class_has_no_rule_name_or_constructor(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    content = (tmp_path / 'ExprRest.js').read_text()
    assert '_RULE_NAME' not in content
    assert '_FIELDS' not in content
    assert 'constructor' not in content


def test_subclass_requires_parent(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    content = (tmp_path / 'AddRest.js').read_text()
    assert "require('./ExprRest')" in content
    assert 'class AddRest extends ExprRest' in content


def test_body_fragment_placed_in_class(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    content = (tmp_path / 'Term.js').read_text()
    assert 'eval()' in content
    assert 'parseInt(this.num.lexeme)' in content


def test_top_fragment_placed_before_requires(tmp_path, monkeypatch):
    model = _minimal_model()
    model['semantic_sections'] = [{"language": "javascript", "fragments": [
        {"class_name": "Program", "kind": "top", "body": "'use strict';"}
    ]}]
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    content = (tmp_path / 'Program.js').read_text()
    assert content.index("'use strict';") < content.index("require(")


def test_import_fragment_placed_before_class(tmp_path, monkeypatch):
    model = _minimal_model()
    model['semantic_sections'] = [{"language": "javascript", "fragments": [
        {"class_name": "Program", "kind": "import", "body": "const fs = require('fs');"}
    ]}]
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    content = (tmp_path / 'Program.js').read_text()
    assert content.index("const fs = require('fs');") < content.index('class Program')


def test_init_fragment_placed_in_constructor(tmp_path, monkeypatch):
    model = _minimal_model()
    model['classes'][0]['fields'] = [{"name": "x", "type": "Token"}]
    model['semantic_sections'] = [{"language": "javascript", "fragments": [
        {"class_name": "Program", "kind": "init", "body": "this.extra = 42;"}
    ]}]
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    content = (tmp_path / 'Program.js').read_text()
    ctor_start = content.index('constructor(')
    ctor_end = content.index('}', ctor_start)
    ctor_body = content[ctor_start:ctor_end]
    assert 'this.extra = 42;' in ctor_body


def test_file_fragment_replaces_entire_file(tmp_path, monkeypatch):
    model = _arith_model()
    model['semantic_sections'][0]['fragments'].append(
        {"class_name": "Env", "kind": "file", "body": "class Env {}\nmodule.exports = { Env };\n"}
    )
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    content = (tmp_path / 'Env.js').read_text()
    assert content == "class Env {}\nmodule.exports = { Env };\n"


def test_language_tag_is_case_insensitive(tmp_path, monkeypatch):
    model = _arith_model()
    model['semantic_sections'][0]['language'] = 'JavaScript'
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    content = (tmp_path / 'Term.js').read_text()
    assert 'parseInt(this.num.lexeme)' in content


def test_emit_generated_main_is_runnable(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    result = subprocess.run(
        ['node', str(tmp_path / 'main.js')],
        input='', capture_output=True, text=True,
    )
    assert result.returncode == 0


@pytest.mark.skip(reason="timing-sensitive: readline EOF races with SIGINT when subprocess.communicate() closes stdin")
def test_emit_generated_main_exits_130_on_sigint(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    env = {k: v for k, v in os.environ.items() if not k.startswith('COV_CORE')}
    proc = subprocess.Popen(
        ['node', str(tmp_path / 'main.js')],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env=env,
    )
    time.sleep(0.1)
    proc.send_signal(signal.SIGINT)
    try:
        stdout, stderr = proc.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        pytest.fail("subprocess did not exit after SIGINT within 5 seconds")
    assert proc.returncode == 130
    assert b'Traceback' not in stderr
    assert b'User interrupted execution by ^C.' in stdout


def test_default_run_returns_instead_of_printing(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_minimal_model())))
    run_main([f'--output={tmp_path}'])
    start_js = (tmp_path / '_Start.js').read_text()
    assert 'return String(this);' in start_js
    assert 'console.log' not in start_js


def test_emit_generated_main_result_value_is_unquoted_string(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    tree_json = json.dumps({
        "kind": "tree",
        "rule": "program",
        "children": [
            ["expr", {
                "kind": "tree", "rule": "Expr", "children": [
                    ["term", {"kind": "tree", "rule": "Term", "children": [
                        ["num", {"kind": "token", "name": "NUM", "lexeme": "3"}]
                    ]}],
                    ["rest", {"kind": "tree", "rule": "ExprRest", "children": []}]
                ]
            }]
        ]
    })
    result = subprocess.run(
        ['node', str(tmp_path / 'main.js')],
        input=tree_json + '\n',
        capture_output=True,
        text=True,
    )
    records = [json.loads(l) for l in result.stdout.splitlines() if l]
    result_records = [r for r in records if r.get('kind') == 'result']
    assert result_records, f"No result record found in: {result.stdout}"
    assert result_records[0]['value'] == '3'


def test_emit_generated_main_non_string_return_is_specification_error(tmp_path, monkeypatch):
    model = _arith_model()
    model['semantic_sections'][0]['fragments'][0] = {
        "class_name": "Program", "kind": "body",
        "body": "_run() {\n    return this.expr.eval();\n}"
    }
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    tree_json = json.dumps({
        "kind": "tree",
        "rule": "program",
        "children": [
            ["expr", {
                "kind": "tree", "rule": "Expr", "children": [
                    ["term", {"kind": "tree", "rule": "Term", "children": [
                        ["num", {"kind": "token", "name": "NUM", "lexeme": "3"}]
                    ]}],
                    ["rest", {"kind": "tree", "rule": "ExprRest", "children": []}]
                ]
            }]
        ]
    })
    result = subprocess.run(
        ['node', str(tmp_path / 'main.js')],
        input=tree_json + '\n',
        capture_output=True,
        text=True,
    )
    records = [json.loads(l) for l in result.stdout.splitlines() if l]
    spec_error_records = [r for r in records if r.get('kind') == 'specification_error']
    assert spec_error_records, f"No specification_error record found in: {result.stdout}"
    assert 'must return a string' in spec_error_records[0]['message']
    assert result.returncode != 0


def _arith_tree_json(lexeme):
    return json.dumps({
        "kind": "tree",
        "rule": "program",
        "children": [
            ["expr", {
                "kind": "tree", "rule": "Expr", "children": [
                    ["term", {"kind": "tree", "rule": "Term", "children": [
                        ["num", {"kind": "token", "name": "NUM", "lexeme": lexeme}]
                    ]}],
                    ["rest", {"kind": "tree", "rule": "ExprRest", "children": []}]
                ]
            }]
        ]
    })


def _run_program_body(tmp_path, monkeypatch, body, input_lines):
    """Emit the arith model with Program's body replaced; run main.js on input_lines.

    Returns (records after the ready record, return code).
    """
    model = _arith_model()
    model['semantic_sections'][0]['fragments'][0] = {
        "class_name": "Program", "kind": "body", "body": body,
    }
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    result = subprocess.run(
        ['node', str(tmp_path / 'main.js')],
        input=''.join(line + '\n' for line in input_lines),
        capture_output=True,
        text=True,
    )
    records = [json.loads(l) for l in result.stdout.splitlines() if l]
    assert records[0] == {"kind": "ready"}
    return records[1:], result.returncode


def test_emit_generated_main_other_exception_returns_runtime_error(tmp_path, monkeypatch):
    body = (
        "_run() {\n"
        "    if (this.expr.term.num.lexeme === '1') return String.fromCodePoint(-5);\n"
        "    return String(this.expr.eval());\n"
        "}"
    )
    records, returncode = _run_program_body(
        tmp_path, monkeypatch, body, [_arith_tree_json('1'), _arith_tree_json('3')])
    assert records == [
        {"kind": "runtime_error", "type": "RangeError", "message": "Invalid code point -5"},
        {"kind": "result", "value": "3"},
    ]
    assert returncode == 0


def test_emit_generated_main_stack_exhaustion_returns_runtime_error(tmp_path, monkeypatch):
    body = (
        "_run() {\n"
        "    if (this.expr.term.num.lexeme === '1') return String(this._depth(100000));\n"
        "    return String(this.expr.eval());\n"
        "}\n"
        "_depth(n) {\n"
        "    return n === 0 ? 0 : 1 + this._depth(n - 1);\n"
        "}"
    )
    records, returncode = _run_program_body(
        tmp_path, monkeypatch, body, [_arith_tree_json('1'), _arith_tree_json('3')])
    assert records[0]['kind'] == 'runtime_error'
    assert records[0]['type'] == 'RangeError'
    assert 'Maximum call stack size exceeded' in records[0]['message']
    assert records[1] == {"kind": "result", "value": "3"}
    assert returncode == 0


def test_emit_generated_main_language_error_subclass_returns_error(tmp_path, monkeypatch):
    body = (
        "_run() {\n"
        "    class Oops extends LanguageError {}\n"
        "    throw new Oops('nope');\n"
        "}"
    )
    records, _ = _run_program_body(tmp_path, monkeypatch, body, [_arith_tree_json('1')])
    assert records[0]['kind'] == 'error'
    assert records[0]['message'] == 'nope'


def test_emit_generated_main_undeserializable_input_is_specification_error(tmp_path, monkeypatch):
    body = "_run() {\n    return String(this.expr.eval());\n}"
    unregistered_rule = json.dumps({"kind": "tree", "rule": "NoSuchRule", "children": []})
    records, returncode = _run_program_body(tmp_path, monkeypatch, body, [unregistered_rule])
    assert records[0]['kind'] == 'specification_error'
    assert returncode != 0


def test_emit_generated_main_thrown_string_keeps_its_text(tmp_path, monkeypatch):
    body = "_run() {\n    throw 'unbound variable x';\n}"
    records, returncode = _run_program_body(tmp_path, monkeypatch, body, [_arith_tree_json('1')])
    assert records[0]['kind'] == 'runtime_error'
    assert records[0]['message'] == 'unbound variable x'
    assert returncode == 0


def test_emit_generated_main_unserializable_exception_fields_still_report(tmp_path, monkeypatch):
    body = (
        "_run() {\n"
        "    if (this.expr.term.num.lexeme === '1') throw { message: 1n };\n"
        "    if (this.expr.term.num.lexeme === '2') {\n"
        "        throw { get message() { throw new Error('no message'); } };\n"
        "    }\n"
        "    return String(this.expr.eval());\n"
        "}"
    )
    records, returncode = _run_program_body(
        tmp_path, monkeypatch, body,
        [_arith_tree_json('1'), _arith_tree_json('2'), _arith_tree_json('3')])
    assert records == [
        {"kind": "runtime_error", "type": "Object", "message": "1"},
        {"kind": "runtime_error", "type": "Object", "message": ""},
        {"kind": "result", "value": "3"},
    ]
    assert returncode == 0


def test_emit_rejects_class_hook(tmp_path, monkeypatch, capsys):
    model = _minimal_model()
    model['semantic_sections'] = [{"language": "javascript", "fragments": [
        {"class_name": "Program", "kind": "class", "body": "X"}
    ]}]
    output_dir = tmp_path / 'out'
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    with pytest.raises(SystemExit) as exc_info:
        run_main([f'--output={output_dir}'])
    assert exc_info.value.code == 1
    assert capsys.readouterr().err == (
        "plcc-javascript-emit: error: 'Program:class': JavaScript has no 'class' hook\n"
    )
    assert not output_dir.exists()


@pytest.mark.parametrize('class_name, kind, message', [
    ('Helper', 'import', "'Helper' is not a class in the grammar"),
    ('ExprRest', 'init', "'ExprRest' is abstract, so it has no generated constructor"),
    ('Program', 'file',
     "'Program' is a class in the grammar; 'file' is only for names that are not"),
])
def test_emit_rejects_misplaced_hook(tmp_path, monkeypatch, capsys, class_name, kind, message):
    model = _arith_model()
    model['semantic_sections'][0]['fragments'] = [
        {"class_name": class_name, "kind": kind, "body": "X"}
    ]
    output_dir = tmp_path / 'out'
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    with pytest.raises(SystemExit) as exc_info:
        run_main([f'--output={output_dir}'])
    assert exc_info.value.code == 1
    assert capsys.readouterr().err == (
        f"plcc-javascript-emit: error: '{class_name}:{kind}': {message}\n"
    )
    assert not output_dir.exists()


def _runtime_from_an_earlier_build(output_dir):
    cache = output_dir / 'runtime' / '__pycache__'
    cache.mkdir(parents=True)
    (output_dir / 'runtime' / 'stale.txt').write_text('')
    (cache / 'stale.pyc').write_text('')
    return cache


def test_emit_replaces_a_runtime_whose_directories_are_read_only(tmp_path, monkeypatch, refusals):
    cache = _runtime_from_an_earlier_build(tmp_path)
    refusals.add(cache)
    refusals.add(cache.parent)
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_minimal_model())))
    run_main([f'--output={tmp_path}'])
    assert not (cache / 'stale.pyc').exists()
    assert not (tmp_path / 'runtime' / 'stale.txt').exists()
    assert any((tmp_path / 'runtime').iterdir())


def test_emit_reports_a_runtime_it_cannot_remove(tmp_path, monkeypatch, capsys, refusals):
    cache = _runtime_from_an_earlier_build(tmp_path)
    refusals.add(cache, clears=False)
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_minimal_model())))
    with pytest.raises(SystemExit) as exc:
        run_main([f'--output={tmp_path}'])
    assert exc.value.code == 1
    assert f'plcc-javascript-emit: error: cannot remove {cache}: ' in capsys.readouterr().err
