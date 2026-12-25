import pytest

from plcc.lang.records import INTERPRETER_RECORD_KINDS, interpreter_record_text


def test_result_text_is_value():
    assert interpreter_record_text({"kind": "result", "value": "42"}) == "42"


def test_result_without_value_is_none():
    assert interpreter_record_text({"kind": "result"}) is None


def test_error_text_is_message_only():
    record = {"kind": "error", "type": "LanguageError", "message": "bad"}
    assert interpreter_record_text(record) == "bad"


def test_runtime_error_text():
    record = {"kind": "runtime_error", "type": "ValueError",
              "message": "chr() arg not in range(0x110000)"}
    assert interpreter_record_text(record) == (
        "Runtime error: ValueError: chr() arg not in range(0x110000)"
    )


def test_runtime_error_empty_message_has_no_separator():
    record = {"kind": "runtime_error", "type": "StackOverflowError", "message": ""}
    assert interpreter_record_text(record) == "Runtime error: StackOverflowError"


def test_runtime_error_empty_type():
    record = {"kind": "runtime_error", "type": "", "message": "boom"}
    assert interpreter_record_text(record) == "Runtime error: boom"


def test_specification_error_text_has_label_and_advice():
    record = {"kind": "specification_error", "type": "TypeError",
              "message": "_run() must return a string, got int"}
    assert interpreter_record_text(record) == (
        "Specification error: TypeError: _run() must return a string, got int\n"
        "Fix the errors in your specification and re-run."
    )


def test_specification_error_empty_message_has_no_separator():
    record = {"kind": "specification_error", "type": "IllegalStateException", "message": ""}
    first_line = interpreter_record_text(record).splitlines()[0]
    assert first_line == "Specification error: IllegalStateException"


def test_unknown_kind_raises():
    with pytest.raises(ValueError):
        interpreter_record_text({"kind": "nope"})


def test_runtime_error_non_string_fields_are_shown_as_text():
    record = {"kind": "runtime_error", "type": "Error", "message": 42}
    assert interpreter_record_text(record) == "Runtime error: Error: 42"


def test_record_kinds():
    assert INTERPRETER_RECORD_KINDS == {
        "result", "error", "runtime_error", "specification_error",
    }


@pytest.mark.parametrize("kind", sorted(INTERPRETER_RECORD_KINDS))
def test_every_record_kind_has_text(kind):
    interpreter_record_text({"kind": kind})  # must not raise
