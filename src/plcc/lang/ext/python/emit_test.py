import io
import json
import os
import signal
import subprocess
import sys

import pytest
from docopt import DocoptExit

from .emit import main as run_main


def _arith_model():
    return {
        "start": "program",
        "classes": [
            {"name": "Program", "abstract": False, "extends": None, "rule_name": "program",
             "fields": [{"name": "expr", "type": "Expr"}]},
            {"name": "Expr", "abstract": False, "extends": None, "rule_name": "Expr",
             "fields": [{"name": "term", "type": "Term"}, {"name": "rest", "type": "ExprRest"}]},
            {"name": "ExprRest", "abstract": True, "extends": None, "rule_name": "ExprRest",
             "fields": []},
            {"name": "AddRest", "abstract": False, "extends": "ExprRest", "rule_name": "ExprRest",
             "fields": [{"name": "term", "type": "Term"}, {"name": "rest", "type": "ExprRest"}]},
            {"name": "NilRest", "abstract": False, "extends": "ExprRest", "rule_name": "ExprRest",
             "fields": []},
            {"name": "Term", "abstract": False, "extends": None, "rule_name": "Term",
             "fields": [{"name": "num", "type": "Token"}]},
        ],
        "semantic_sections": [
            {
                "language": "Python",
                "fragments": [
                    {"class_name": "Program", "kind": "body", "body": "def _run(self):\n    return str(self.expr.eval())"},
                    {"class_name": "AddRest", "kind": "body", "body": "def eval(self, acc):\n    return self.rest.eval(acc + self.term.eval())"},
                    {"class_name": "NilRest", "kind": "body", "body": "def eval(self, acc):\n    return acc"},
                    {"class_name": "Term", "kind": "body", "body": "def eval(self):\n    return int(self.num.lexeme)"},
                    {"class_name": "Expr", "kind": "body", "body": "def eval(self):\n    return self.rest.eval(self.term.eval())"},
                ]
            }
        ]
    }


def _minimal_model():
    return {
        "start": "program",
        "classes": [
            {"name": "Program", "abstract": False, "extends": None,
             "fields": [], "rule_name": "program"},
        ],
        "semantic_sections": [],
    }


def test_emit_generates_start_py(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_minimal_model())))
    run_main([f'--output={tmp_path}'])
    assert (tmp_path / '_Start.py').exists()


def test_start_class_extends_start(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_minimal_model())))
    run_main([f'--output={tmp_path}'])
    program_py = (tmp_path / 'Program.py').read_text()
    assert 'from _Start import _Start' in program_py
    assert 'class Program(_Start' in program_py


def test_non_start_class_does_not_extend_start(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    term_py = (tmp_path / 'Term.py').read_text()
    assert '_Start' not in term_py


def test_start_class_with_semantics_still_extends_start(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    program_py = (tmp_path / 'Program.py').read_text()
    assert 'from _Start import _Start' in program_py
    assert 'class Program(_Start' in program_py


def test_start_class_with_explicit_parent_does_not_get_start(tmp_path, monkeypatch):
    model = _minimal_model()
    model['classes'][0]['extends'] = 'SomeBase'
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    program_py = (tmp_path / 'Program.py').read_text()
    assert '_Start' not in program_py


def test_no_args_prints_usage():
    with pytest.raises((DocoptExit, SystemExit)):
        run_main([])


def test_emit_produces_one_py_file_per_class(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    class_names = ["Program", "Expr", "ExprRest", "AddRest", "NilRest", "Term"]
    for name in class_names:
        assert (tmp_path / f'{name}.py').exists(), f"{name}.py missing"


def test_emit_produces_main_py(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    assert (tmp_path / 'main.py').exists()


def test_emit_copies_runtime_directory(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    assert (tmp_path / 'runtime' / 'base.py').exists()
    assert (tmp_path / 'runtime' / 'registry.py').exists()
    assert (tmp_path / 'runtime' / 'deserialize.py').exists()
    assert not (tmp_path / 'runtime' / 'base_test.py').exists()


def test_emit_class_file_contains_body_fragment(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    term_py = (tmp_path / 'Term.py').read_text()
    assert 'def eval(self):' in term_py
    assert 'int(self.num.lexeme)' in term_py


def test_emit_class_file_imports_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    program_py = (tmp_path / 'Program.py').read_text()
    assert 'import runtime.base as _plcc' in program_py


def test_emit_class_file_imports_language_error(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_minimal_model())))
    run_main([f'--output={tmp_path}'])
    program_py = (tmp_path / 'Program.py').read_text()
    assert 'from runtime.base import LanguageError' in program_py


def test_emit_subclass_imports_parent(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    addrest_py = (tmp_path / 'AddRest.py').read_text()
    assert 'from ExprRest import ExprRest' in addrest_py


def test_emit_file_fragment_written_verbatim(tmp_path, monkeypatch):
    model = _arith_model()
    model['semantic_sections'][0]['fragments'].append(
        {"class_name": "Env", "kind": "file", "body": "class Env:\n    pass\n"}
    )
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    env_py = (tmp_path / 'Env.py').read_text()
    assert 'class Env:' in env_py


def test_emit_generated_main_is_runnable(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    result = subprocess.run(
        [sys.executable, str(tmp_path / 'main.py')],
        input='',
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0


def test_emit_generated_main_exits_130_on_sigint(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_arith_model())))
    run_main([f'--output={tmp_path}'])
    env = {k: v for k, v in os.environ.items() if not k.startswith('COV_CORE')}
    proc = subprocess.Popen(
        [sys.executable, str(tmp_path / 'main.py')],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    # main.py prints its ready record before it can handle SIGINT, so wait for
    # the reply to a line of input: only the stdin loop can have sent that.
    proc.stdin.write(_arith_tree_json('3').encode() + b'\n')
    proc.stdin.flush()
    assert json.loads(proc.stdout.readline()) == {"kind": "ready"}
    assert json.loads(proc.stdout.readline()) == {"kind": "result", "value": "3"}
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


def test_emit_class_file_contains_body_fragment_when_language_is_lowercase(tmp_path, monkeypatch):
    model = _arith_model()
    model['semantic_sections'][0]['language'] = 'python'
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    term_py = (tmp_path / 'Term.py').read_text()
    assert 'def eval(self):' in term_py


def test_emit_generated_main_emits_ready_on_startup(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_minimal_model())))
    run_main([f'--output={tmp_path}'])
    result = subprocess.run(
        [sys.executable, str(tmp_path / 'main.py')],
        input='',
        capture_output=True,
        text=True,
    )
    first_line = result.stdout.splitlines()[0] if result.stdout else ''
    assert json.loads(first_line) == {"kind": "ready"}


def test_emit_generated_main_language_error_returns_error_record(tmp_path, monkeypatch):
    model = _arith_model()
    model['semantic_sections'][0]['fragments'].append({
        "class_name": "Program", "kind": "body",
        "body": "def _run(self):\n    from runtime.base import LanguageError\n    raise LanguageError('type mismatch')"
    })
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    tree_json = json.dumps({
        "kind": "tree",
        "rule": "program",
        "children": [
            ["expr", {
                "kind": "tree", "rule": "Expr", "children": [
                    ["term", {"kind": "tree", "rule": "Term", "children": [
                        ["num", {"kind": "token", "name": "NUM", "lexeme": "1"}]
                    ]}],
                    ["rest", {"kind": "tree", "rule": "ExprRest", "children": []}]
                ]
            }]
        ]
    })
    result = subprocess.run(
        [sys.executable, str(tmp_path / 'main.py')],
        input=tree_json + '\n',
        capture_output=True,
        text=True,
    )
    records = [json.loads(l) for l in result.stdout.splitlines() if l]
    error_records = [r for r in records if r.get('kind') == 'error']
    assert error_records, f"No error record found in: {result.stdout}"
    assert error_records[0]['message'] == 'type mismatch'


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
    """Emit the arith model with Program's body replaced; run main.py on input_lines.

    Returns (records after the ready record, return code).
    """
    model = _arith_model()
    model['semantic_sections'][0]['fragments'][0] = {
        "class_name": "Program", "kind": "body", "body": body,
    }
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    result = subprocess.run(
        [sys.executable, str(tmp_path / 'main.py')],
        input=''.join(line + '\n' for line in input_lines),
        capture_output=True,
        text=True,
    )
    records = [json.loads(l) for l in result.stdout.splitlines() if l]
    assert records[0] == {"kind": "ready"}
    return records[1:], result.returncode


def test_emit_generated_main_other_exception_returns_runtime_error(tmp_path, monkeypatch):
    body = (
        "def _run(self):\n"
        "    if self.expr.term.num.lexeme == '1':\n"
        "        raise ValueError('stack underflow')\n"
        "    return str(self.expr.eval())"
    )
    records, returncode = _run_program_body(
        tmp_path, monkeypatch, body, [_arith_tree_json('1'), _arith_tree_json('3')])
    assert records == [
        {"kind": "runtime_error", "type": "ValueError", "message": "stack underflow"},
        {"kind": "result", "value": "3"},
    ]
    assert returncode == 0


def test_emit_generated_main_recursion_error_returns_runtime_error(tmp_path, monkeypatch):
    body = (
        "def _run(self):\n"
        "    if self.expr.term.num.lexeme == '1':\n"
        "        return str(self._depth(100000))\n"
        "    return str(self.expr.eval())\n"
        "\n"
        "def _depth(self, n):\n"
        "    return 0 if n == 0 else 1 + self._depth(n - 1)"
    )
    records, returncode = _run_program_body(
        tmp_path, monkeypatch, body, [_arith_tree_json('1'), _arith_tree_json('3')])
    assert records[0]['kind'] == 'runtime_error'
    assert records[0]['type'] == 'RecursionError'
    assert records[1] == {"kind": "result", "value": "3"}
    assert returncode == 0


def test_emit_generated_main_language_error_subclass_returns_error(tmp_path, monkeypatch):
    body = (
        "def _run(self):\n"
        "    class Oops(LanguageError):\n"
        "        pass\n"
        "    raise Oops('nope')"
    )
    records, _ = _run_program_body(tmp_path, monkeypatch, body, [_arith_tree_json('1')])
    assert records[0]['kind'] == 'error'
    assert records[0]['message'] == 'nope'


def test_emit_generated_main_undeserializable_input_is_specification_error(tmp_path, monkeypatch):
    body = "def _run(self):\n    return str(self.expr.eval())"
    unregistered_rule = json.dumps({"kind": "tree", "rule": "NoSuchRule", "children": []})
    records, returncode = _run_program_body(tmp_path, monkeypatch, body, [unregistered_rule])
    assert records[0]['kind'] == 'specification_error'
    assert returncode != 0


def test_default_run_returns_instead_of_printing(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(_minimal_model())))
    run_main([f'--output={tmp_path}'])
    start_py = (tmp_path / '_Start.py').read_text()
    assert 'return str(self)' in start_py
    assert 'print(' not in start_py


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
        [sys.executable, str(tmp_path / 'main.py')],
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
        "body": "def _run(self):\n    return self.expr.eval()"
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
        [sys.executable, str(tmp_path / 'main.py')],
        input=tree_json + '\n',
        capture_output=True,
        text=True,
    )
    records = [json.loads(l) for l in result.stdout.splitlines() if l]
    spec_error_records = [r for r in records if r.get('kind') == 'specification_error']
    assert spec_error_records, f"No specification_error record found in: {result.stdout}"
    assert 'must return a string' in spec_error_records[0]['message']
    assert result.returncode != 0


def test_emit_rejects_field_name_colliding_with_reserved_word(tmp_path, monkeypatch, capsys):
    model = _minimal_model()
    model['classes'][0]['fields'] = [{"name": "class", "type": "Token"}]
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    with pytest.raises(SystemExit) as exc_info:
        run_main([f'--output={tmp_path}'])
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert 'plcc-python-emit: error:' in captured.err
    assert "field 'class'" in captured.err
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('class_name, kind, message', [
    ('Helper', 'import', "'Helper' is not a class in the grammar"),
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
        f"plcc-python-emit: error: '{class_name}:{kind}': {message}\n"
    )
    assert not output_dir.exists()


def test_emit_renders_init_hook_on_abstract_class(tmp_path, monkeypatch):
    model = _arith_model()
    model['semantic_sections'][0]['fragments'] = [
        {"class_name": "ExprRest", "kind": "init", "body": "self.seen = 0"}
    ]
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])
    assert 'self.seen = 0' in (tmp_path / 'ExprRest.py').read_text()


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
    assert f'plcc-python-emit: error: cannot remove {cache}: ' in capsys.readouterr().err
