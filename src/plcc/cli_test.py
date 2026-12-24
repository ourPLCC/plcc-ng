import pytest

from plcc.cli import parse_args

_DOC = """Usage: test [-t]
Options:
  -t --trace  Trace.
"""

_DOC_POSITIONAL = """Usage: test FILE
"""


def test_valid_args_returns_dict():
    args = parse_args(_DOC, ['-t'])
    assert args['--trace'] is True


def test_unrecognized_short_option_exits_1(capsys):
    with pytest.raises(SystemExit) as exc:
        parse_args(_DOC, ['-x'])
    assert exc.value.code == 1
    _, err = capsys.readouterr()
    assert "error: unrecognized option '-x'" in err
    assert "Usage:" in err


def test_unrecognized_long_option_exits_1(capsys):
    with pytest.raises(SystemExit) as exc:
        parse_args(_DOC, ['--unknown'])
    assert exc.value.code == 1
    _, err = capsys.readouterr()
    assert "error: unrecognized option '--unknown'" in err
    assert "Usage:" in err


def test_duplicate_option_exits_1(capsys):
    with pytest.raises(SystemExit) as exc:
        parse_args(_DOC, ['-t', '-t'])
    assert exc.value.code == 1
    _, err = capsys.readouterr()
    assert "error: duplicate option '--trace'" in err
    assert "Usage:" in err


def test_missing_positional_passes_through_unchanged(capsys):
    with pytest.raises(SystemExit) as exc:
        parse_args(_DOC_POSITIONAL, [])
    _, err = capsys.readouterr()
    # Our rewriter did NOT touch this — no "error: unrecognized/duplicate" prefix
    assert "error: unrecognized" not in err
    assert "error: duplicate" not in err
    # docopt's original message is carried in the exception code
    assert "Usage:" in str(exc.value.code)


_DOC_VERBOSE = """test

Usage:
    test --out=DIR [options] [FILE ...]

Options:
    --out=DIR               Directory.
    -t --trace              Trace.
    -h --help               Show this message.
    -v                      Increase verbosity.
    --format=FMT            Format [default: text].
"""


@pytest.mark.parametrize("flags, level", [
    ([], 0),
    (["-v"], 1),
    (["-vv"], 2),
    (["-vvv"], 3),
    (["-v", "-v"], 2),
    (["-v", "a", "-vv"], 3),
    (["-tvv"], 2),
])
def test_v_is_counted_though_usage_does_not_repeat_it(flags, level):
    args = parse_args(_DOC_VERBOSE, ["--out=d", *flags])
    assert args["-v"] == level
    assert args["--trace"] is ("-tvv" in flags)
    assert args["--format"] == "text"


def test_help_prints_the_doc_as_written(capsys):
    with pytest.raises(SystemExit) as exc:
        parse_args(_DOC_VERBOSE, ["--help"])
    assert not exc.value.code
    assert capsys.readouterr().out == _DOC_VERBOSE


def test_usage_in_unrecognized_option_error_is_as_written(capsys):
    with pytest.raises(SystemExit):
        parse_args(_DOC_VERBOSE, ["--out=d", "--unknown"])
    err = capsys.readouterr().err
    assert "test --out=DIR [options] [FILE ...]" in err
    assert "[-v" not in err


def test_usage_in_missing_argument_error_is_as_written():
    with pytest.raises(SystemExit) as exc:
        parse_args(_DOC_VERBOSE, [])
    assert "test --out=DIR [options] [FILE ...]" in str(exc.value.code)
    assert "[-v" not in str(exc.value.code)
