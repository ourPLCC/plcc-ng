import io
import json as _json
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock as _MagicMock

import pytest

import plcc.cmd.rep as _rep_module
from plcc.verbose import VerboseContext
from .rep import RepHandler
from ._test_helpers import (
    _proc, _tree_record, _error_record, _error_record_with_source,
    _eof_error_record, _ready_record, _specification_error_record,
    _runtime_error_record,
)


def test_main_constructs_runner_without_submit_mode(monkeypatch, tmp_path):
    """plcc-rep uses the single incremental SourceRunner (no SubmitOn)."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "grammar.plcc").write_text("")
    build = tmp_path / "plcc-ng"
    build.mkdir()
    (build / ".spec").write_text(str(tmp_path / "grammar.plcc"))
    (build / "spec.json").write_text(_json.dumps({"semantics": {"language": "Python"}}))
    (build / "ll1.json").write_text("{}")

    captured = {}

    def capturing_runner(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        m = _MagicMock()
        m.run.return_value = None
        return m

    monkeypatch.setattr(_rep_module, "SourceRunner", capturing_runner)
    monkeypatch.setattr("subprocess.run", lambda *a, **kw: _MagicMock(returncode=0, stderr=b""))
    monkeypatch.setattr("subprocess.Popen",
                        lambda *a, **kw: _MagicMock(
                            stdin=_MagicMock(), wait=_MagicMock(),
                            stdout=io.BytesIO(b'{"kind":"ready"}\n'),
                        ))

    _rep_module.main(["--spec=grammar.plcc"])

    assert "submit_on" not in captured["kwargs"]
    assert captured["args"] == ()


def _make_interpreter(response=b'{"kind":"result","value":"42"}\n'):
    interp = SimpleNamespace()
    interp.stdin = io.BytesIO()
    interp.stdout = io.BytesIO(response)
    return interp


def _make_dead_interpreter(returncode):
    """Simulate an interpreter whose stdout is closed (empty) and has exited."""
    interp = SimpleNamespace()
    interp.stdin = io.BytesIO()
    interp.stdout = io.BytesIO(b"")   # empty — readline() returns b""
    interp.poll = lambda: returncode
    return interp


@pytest.fixture()
def handler(monkeypatch):
    interp = _make_interpreter()
    return RepHandler(
        spec_path="build/spec.json",
        ll1_path="build/ll1.json",
        interpreter=interp,
        verbose_format="text",
    ), interp


def test_feed_returns_false_when_no_tree(monkeypatch, handler):
    h, _ = handler
    procs = iter([_proc(), _proc(stdout=b"")])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    assert h.feed(b"1+\n", "-") == b"1+\n"


def test_feed_returns_true_when_tree_produced(monkeypatch, handler):
    h, _ = handler
    procs = iter([_proc(), _proc(stdout=_tree_record())])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    assert h.feed(b"42\n", "-") == b""


def test_feed_does_not_contact_interpreter_when_no_tree(monkeypatch, handler):
    h, interp = handler
    procs = iter([_proc(), _proc(stdout=b"")])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    h.feed(b"1+\n", "-")
    assert interp.stdin.tell() == 0  # nothing written to interpreter


def test_feed_sends_tree_to_interpreter(monkeypatch, handler):
    h, interp = handler
    procs = iter([_proc(), _proc(stdout=_tree_record())])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    h.feed(b"42\n", "-")
    written = interp.stdin.getvalue()
    assert b"tree" in written


def test_feed_prints_result(monkeypatch, handler, capsys):
    h, _ = handler
    procs = iter([_proc(), _proc(stdout=_tree_record())])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    h.feed(b"42\n", "-")
    out, _ = capsys.readouterr()
    assert "42" in out


def test_feed_returns_true_on_error_record(monkeypatch, handler):
    h, _ = handler
    procs = iter([_proc(), _proc(stdout=_error_record())])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    assert h.feed(b"bad\n", "-") == b""


def test_feed_accepts_eof_kwarg(monkeypatch, handler):
    h, _ = handler
    procs = iter([_proc(), _proc(stdout=b"")])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    assert h.feed(b"\n", "-", eof=True) == b""


def test_feed_handles_non_dict_json_number_from_interpreter(monkeypatch, handler, capsys):
    # Interpreter emits a bare JSON number then a proper result record.
    response = b'42\n{"kind":"result","value":"ok"}\n'
    h, _ = handler
    h._interpreter.stdout = io.BytesIO(response)
    procs = iter([_proc(), _proc(stdout=_tree_record())])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    h.feed(b"1\n", "-")
    out, _ = capsys.readouterr()
    assert "42" in out
    assert "ok" in out


def test_feed_handles_non_dict_json_array_from_interpreter(monkeypatch, handler, capsys):
    # Interpreter emits a JSON array then a proper result record.
    response = b'[1,2,3]\n{"kind":"result","value":"done"}\n'
    h, _ = handler
    h._interpreter.stdout = io.BytesIO(response)
    procs = iter([_proc(), _proc(stdout=_tree_record())])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    h.feed(b"1\n", "-")
    out, _ = capsys.readouterr()
    assert "[1, 2, 3]" in out or "[1,2,3]" in out
    assert "done" in out


# --- EOF error detection ---

def test_feed_returns_false_for_eof_only_error_when_trial(monkeypatch, handler):
    h, _ = handler
    procs = iter([_proc(), _proc(stdout=_eof_error_record())])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    assert h.feed(b"1+\n", "-", eof=False) == b"1+\n"


def test_feed_returns_true_for_eof_only_error_when_force_submit(monkeypatch, handler):
    h, _ = handler
    procs = iter([_proc(), _proc(stdout=_eof_error_record())])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    assert h.feed(b"1+\n", "-", eof=True) == b""


def test_feed_suppresses_output_for_eof_error_when_trial(monkeypatch, handler, capsys):
    h, _ = handler
    procs = iter([_proc(), _proc(stdout=_eof_error_record("expected PLUS"))])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    h.feed(b"1+\n", "-", eof=False)
    out, _ = capsys.readouterr()
    assert out == ""


def test_feed_shows_output_for_eof_error_when_force_submit(monkeypatch, handler, capsys):
    h, _ = handler
    procs = iter([_proc(), _proc(stdout=_eof_error_record("expected PLUS"))])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    h.feed(b"1+\n", "-", eof=True)
    out, _ = capsys.readouterr()
    assert "expected PLUS" in out


def test_feed_returns_true_for_genuine_error_regardless_of_eof(monkeypatch, handler):
    h, _ = handler
    procs = iter([_proc(), _proc(stdout=_error_record("bad token"))])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    assert h.feed(b"@\n", "-", eof=False) == b""


def test_feed_holds_trailing_extensible_without_dispatch(monkeypatch, handler):
    from ._test_helpers import _hold_record
    h, interp = handler
    procs = iter([_proc(), _proc(stdout=_tree_record() + _hold_record(col=1))])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    assert h.feed(b"3\n", "-", eof=False) == b"3\n"
    assert interp.stdin.tell() == 0  # extensible tree was NOT sent to interpreter


# --- child_flags propagation ---

def test_feed_passes_child_flags_to_subprocesses(monkeypatch):
    calls = []

    def mock_popen(args, **kwargs):
        calls.append(list(args))
        return _proc()

    monkeypatch.setattr(subprocess, "Popen", mock_popen)
    h = RepHandler(
        spec_path="s", ll1_path="l",
        interpreter=_make_interpreter(),
        verbose_format="text",
        child_flags=["--verbose"],
    )
    h.feed(b"x\n", "-")
    assert any("--verbose" in c for c in calls)


def test_feed_reformats_child_verbose_events(monkeypatch, capsys):
    verbose = VerboseContext("test", None, level=1, fmt="text")
    h = RepHandler(
        spec_path="build/spec.json",
        ll1_path="build/ll1.json",
        interpreter=_make_interpreter(),
        verbose_format="text",
        verbose=verbose,
    )
    tokens_stderr = (
        b'{"stage": "plcc-tokens", "event": "started", "message": "tokenizing"}\n'
    )
    procs = iter([
        _proc(stderr=tokens_stderr),
        _proc(stdout=_tree_record(), stderr=b""),
    ])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    h.feed(b"42\n", "-")
    _, err = capsys.readouterr()
    assert "plcc-tokens: started: tokenizing" in err


# --- error location format ---

def test_feed_error_shows_location_in_stdout(monkeypatch, handler, capsys):
    h, _ = handler
    procs = iter([_proc(), _proc(stdout=_error_record_with_source("bad char", file="-", line=1, col=1))])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    h.feed(b"@\n", "-")
    out, _ = capsys.readouterr()
    assert "-:1:1" in out


def test_feed_error_renders_file_line_col(monkeypatch, handler, capsys):
    h, _ = handler
    procs = iter([_proc(), _proc(stdout=_error_record_with_source("bad", file="foo.txt", line=3, col=7))])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    h.feed(b"bad\n", "-")
    out, _ = capsys.readouterr()
    assert "foo.txt:3:7" in out
    assert "bad" in out


def test_feed_error_with_no_location_shows_stage(monkeypatch, handler, capsys):
    h, _ = handler
    procs = iter([_proc(), _proc(stdout=_error_record("bad char", stage="plcc-tokens"))])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    h.feed(b"@\n", "-")
    out, _ = capsys.readouterr()
    assert "plcc-tokens: error: bad char" in out


def test_feed_exits_130_when_interpreter_killed_by_signal(monkeypatch, capsys):
    interp = _make_dead_interpreter(returncode=-2)  # SIGINT on Unix
    h = RepHandler(
        spec_path="build/spec.json",
        ll1_path="build/ll1.json",
        interpreter=interp,
        verbose_format="text",
    )
    procs = iter([_proc(), _proc(stdout=_tree_record())])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    with pytest.raises(SystemExit) as exc_info:
        h.feed(b"42\n", "-")
    assert exc_info.value.code == 130
    _, err = capsys.readouterr()
    assert "unexpectedly" not in err


def test_feed_exits_130_when_interpreter_exits_130(monkeypatch, capsys):
    interp = _make_dead_interpreter(returncode=130)
    h = RepHandler(
        spec_path="build/spec.json",
        ll1_path="build/ll1.json",
        interpreter=interp,
        verbose_format="text",
    )
    procs = iter([_proc(), _proc(stdout=_tree_record())])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    with pytest.raises(SystemExit) as exc_info:
        h.feed(b"42\n", "-")
    assert exc_info.value.code == 130
    _, err = capsys.readouterr()
    assert "unexpectedly" not in err


def test_feed_stops_at_first_error(monkeypatch, handler, capsys):
    # Two error records arrive. Only the first should be printed.
    h, _ = handler
    two_errors = (
        _error_record_with_source("first error", col=1) +
        _error_record_with_source("second error", col=2)
    )
    procs = iter([_proc(), _proc(stdout=two_errors)])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    h.feed(b"ab\n", "-")
    out, _ = capsys.readouterr()
    assert "first error" in out
    assert "second error" not in out


def test_render_record_error_prints_only_message(capsys):
    record = {"kind": "error", "type": "TypeError", "message": "bad value"}
    _rep_module._render_record(record, "text")
    out, _ = capsys.readouterr()
    assert "bad value" in out
    assert "TypeError" not in out


def test_render_record_specification_error_prints_spec_error_message(capsys):
    record = {"kind": "specification_error", "type": "ValueError", "message": "stack underflow"}
    with pytest.raises(SystemExit) as exc_info:
        _rep_module._render_record(record, "text")
    assert exc_info.value.code != 0
    out, err = capsys.readouterr()
    combined = out + err
    assert "Specification error" in combined
    assert "stack underflow" in combined
    assert "Fix the errors" in combined


def test_render_record_runtime_error_prints_label_and_continues(capsys):
    record = {"kind": "runtime_error", "type": "ValueError",
              "message": "chr() arg not in range(0x110000)"}
    _rep_module._render_record(record, "text")
    out, _ = capsys.readouterr()
    assert "Runtime error: ValueError: chr() arg not in range(0x110000)" in out
    assert "Fix the errors" not in out


def test_render_record_runtime_error_json_format_prints_record(capsys):
    record = {"kind": "runtime_error", "type": "ValueError", "message": "boom"}
    _rep_module._render_record(record, "json")
    out, _ = capsys.readouterr()
    assert _json.loads(out.strip()) == record


def test_render_record_unknown_kind_prints_plccng_error(capsys):
    record = {"kind": "unexpected_kind", "type": "X", "message": "oops"}
    with pytest.raises(SystemExit) as exc_info:
        _rep_module._render_record(record, "text")
    assert exc_info.value.code != 0
    out, err = capsys.readouterr()
    combined = out + err
    assert "plcc-ng error" in combined
    assert "report" in combined.lower()


def test_wait_for_ready_succeeds_when_interpreter_sends_ready():
    interp = SimpleNamespace()
    interp.stdout = io.BytesIO(b'{"kind":"ready"}\n{"kind":"result","value":"42"}\n')
    _rep_module._wait_for_ready(interp)  # must not raise or exit


def test_wait_for_ready_exits_with_spec_error_when_interpreter_sends_eof(capsys):
    interp = SimpleNamespace()
    interp.stdin = io.BytesIO()
    interp.stdout = io.BytesIO(b"")  # EOF immediately
    with pytest.raises(SystemExit) as exc_info:
        _rep_module._wait_for_ready(interp)
    assert exc_info.value.code != 0
    out, err = capsys.readouterr()
    combined = out + err
    assert "Specification error" in combined
    assert "Fix the errors" in combined


def test_wait_for_ready_exits_with_plccng_error_when_interpreter_sends_non_ready_record(capsys):
    interp = SimpleNamespace()
    interp.stdout = io.BytesIO(b'{"kind":"result","value":"x"}\n')
    with pytest.raises(SystemExit) as exc_info:
        _rep_module._wait_for_ready(interp)
    assert exc_info.value.code != 0
    out, err = capsys.readouterr()
    combined = out + err
    assert "plcc-ng error" in combined
    assert "report" in combined.lower()


def test_feed_exits_on_specification_error_from_interpreter(monkeypatch, handler, capsys):
    h, interp = handler
    interp.stdout = io.BytesIO(_specification_error_record())
    procs = iter([_proc(), _proc(stdout=_tree_record())])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    with pytest.raises(SystemExit) as exc_info:
        h.feed(b"42\n", "-")
    assert exc_info.value.code != 0


def test_feed_continues_after_runtime_error_from_interpreter(monkeypatch, handler, capsys):
    h, interp = handler
    interp.stdout = io.BytesIO(_runtime_error_record())
    procs = iter([_proc(), _proc(stdout=_tree_record())])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: next(procs))
    h.feed(b"42\n", "-")
    out, _ = capsys.readouterr()
    assert "Runtime error: ValueError" in out


def _setup_rep_main(monkeypatch, tmp_path):
    """Set up filesystem and stubs for rep main() tests."""
    import json as _j
    monkeypatch.chdir(tmp_path)
    (tmp_path / "grammar.plcc").write_text("")
    build = tmp_path / "plcc-ng"
    build.mkdir()
    (build / ".spec").write_text(str(tmp_path / "grammar.plcc"))
    spec = {"semantics": {"language": "Python"}}
    (build / "spec.json").write_text(_j.dumps(spec))
    (build / "ll1.json").write_text("{}")
    monkeypatch.setattr(
        "subprocess.run",
        lambda *a, **kw: _MagicMock(returncode=0, stderr=b""),
    )
    monkeypatch.setattr(
        "subprocess.Popen",
        lambda *a, **kw: _MagicMock(
            stdin=_MagicMock(), wait=_MagicMock(),
            stdout=io.BytesIO(b'{"kind":"ready"}\n'),
        ),
    )
    monkeypatch.setattr(_rep_module, "SourceRunner",
                        lambda **kw: type("R", (), {"run": lambda self, s, h: True})())
    monkeypatch.setattr("plcc.cmd.rep.get_version", lambda: "1.2.3")



def test_rep_main_default_prints_no_banner_to_stdout(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "grammar.plcc").write_text("")
    monkeypatch.setattr(
        "subprocess.run",
        lambda *a, **kw: _MagicMock(returncode=1, stderr=b""),
    )
    monkeypatch.setattr("plcc.cmd.rep.get_version", lambda: "1.2.3")
    with pytest.raises(SystemExit):
        _rep_module.main([])
    out, _ = capsys.readouterr()
    assert "plcc-ng" not in out


def test_rep_main_banner_prints_version_to_stderr(monkeypatch, tmp_path, capsys):
    _setup_rep_main(monkeypatch, tmp_path)
    _rep_module.main(["--banner"])
    _, err = capsys.readouterr()
    assert "plcc-ng 1.2.3" in err


def test_rep_main_banner_prints_grammar_to_stderr(monkeypatch, tmp_path, capsys):
    _setup_rep_main(monkeypatch, tmp_path)
    _rep_module.main(["--banner"])
    _, err = capsys.readouterr()
    assert "spec:" in err
    assert str(tmp_path / "grammar.plcc") in err


def test_rep_main_banner_prints_running_line_to_stderr(monkeypatch, tmp_path, capsys):
    _setup_rep_main(monkeypatch, tmp_path)
    _rep_module.main(["--banner"])
    _, err = capsys.readouterr()
    assert "Running Python." in err


def test_rep_help_has_output_section():
    import plcc.cmd.rep as m
    assert "Output:" in m.__doc__
    assert "--banner" in m.__doc__


def test_rep_help_has_diagnostics_section():
    import plcc.cmd.rep as m
    assert "Diagnostics:" in m.__doc__


def test_rep_help_says_files_replace_interactive_mode():
    import plcc.cmd.rep as m
    [source] = [l for l in m.__doc__.splitlines() if l.startswith("    SOURCE ")]
    assert "Source files to evaluate." in source
    assert "Omit, or pass -, to enter interactive mode." in source
    assert "before" not in source


_RESULT = b'{"kind": "result", "value": "42"}\n'


def _read(response, verbose_format="text", times=1):
    interp = _make_interpreter(response)
    interp.poll = lambda: 0  # a missed record exits instead of blocking
    for _ in range(times):
        _rep_module._read_response(interp.stdout, interp, verbose_format)


def test_partial_line_before_result(capsys):
    _read(b'7' + _RESULT)
    assert capsys.readouterr().out == "7\n42\n"


def test_partial_line_keeps_whitespace(capsys):
    _read(b' 7 ' + _RESULT)
    assert capsys.readouterr().out == " 7 \n42\n"


def test_several_stray_lines_last_partial(capsys):
    _read(b'a\nb' + _RESULT)
    assert capsys.readouterr().out == "a\nb\n42\n"


def test_partial_line_with_braces(capsys):
    _read(b'{x} {"' + _RESULT)
    assert capsys.readouterr().out == '{x} {"\n42\n'


def test_partial_line_with_json_object(capsys):
    _read(b'{"a": 1}' + _RESULT)
    assert capsys.readouterr().out == '{"a": 1}\n42\n'


def test_partial_line_with_open_json(capsys):
    _read(b'{"x":' + _RESULT)
    assert capsys.readouterr().out == '{"x":\n42\n'


def test_result_value_containing_record_json(capsys):
    value = '{"kind": "result", "value": "x"}'
    record = _json.dumps({"kind": "result", "value": value}).encode() + b"\n"
    _read(b'7' + record)
    assert capsys.readouterr().out == '7\n' + value + '\n'


def test_nested_record_is_stray(capsys):
    stray = '[{"kind": "result", "value": "x"}]\n'
    _read(stray.encode() + _RESULT)
    assert capsys.readouterr().out == stray + "42\n"


def test_unknown_trailing_kind_is_stray(capsys):
    stray = '7{"kind": "zap"}\n'
    _read(stray.encode() + _RESULT)
    assert capsys.readouterr().out == stray + "42\n"


@pytest.mark.parametrize("kind", ["error", "runtime_error"])
def test_partial_line_before_error_kinds(kind, capsys):
    record = _json.dumps({"kind": kind, "type": "T", "message": "boom"})
    _read(b'7' + record.encode() + b"\n")
    out, err = capsys.readouterr()
    assert out.startswith("7\n")
    assert "boom" in out + err


def test_partial_line_before_specification_error(capsys):
    with pytest.raises(SystemExit) as exc_info:
        _read(b'7' + _specification_error_record("boom"))
    assert exc_info.value.code == 1
    out, err = capsys.readouterr()
    assert out.startswith("7\n")
    assert "Specification error: ValueError: boom" in out + err


def test_partial_line_json_format(capsys):
    _read(b'7' + _RESULT, verbose_format="json")
    stray, record = capsys.readouterr().out.splitlines()
    assert stray == "7"
    assert _json.loads(record) == {"kind": "result", "value": "42"}


def test_partial_line_does_not_consume_next_response(capsys):
    _read(b'7' + _RESULT + b'8' + _RESULT, times=2)
    assert capsys.readouterr().out == "7\n42\n8\n42\n"


def test_trailing_kind_that_is_not_a_string_is_stray(capsys):
    stray = '7{"kind": []}\n'
    _read(stray.encode() + _RESULT)
    assert capsys.readouterr().out == stray + "42\n"


_BIG = '1' * 5000  # json refuses integers this long with a plain ValueError
_DEEP = '{"a":' * 20000 + '1' + '}' * 20000  # json raises RecursionError


@pytest.mark.parametrize("stray", [_BIG, 'x{"a":' + _BIG + '}', _DEEP, 'x' + _DEEP],
                         ids=["big", "x-big", "deep", "x-deep"])
@pytest.mark.parametrize("ending", ["", "\n"], ids=["partial", "whole"])
def test_stray_text_json_refuses_to_parse(stray, ending, capsys):
    _read((stray + ending).encode() + _RESULT)
    assert capsys.readouterr().out == stray + "\n42\n"


def test_partial_line_before_record_with_windows_line_ending(capsys):
    _read(b'7' + _RESULT.replace(b'\n', b'\r\n'))
    assert capsys.readouterr().out == "7\n42\n"
