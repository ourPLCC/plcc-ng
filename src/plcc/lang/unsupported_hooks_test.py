import pytest

from .unsupported_hooks import check_unsupported_hooks, reject_unsupported_hooks


def _frag(class_name, kind):
    return {'class_name': class_name, 'kind': kind, 'body': ''}


def test_supported_hooks_give_no_errors():
    frags = [_frag('Prog', k) for k in ('top', 'import', 'body', 'file')]
    assert check_unsupported_hooks(frags, 'Haskell', {'class', 'init'}) == []


def test_error_names_the_class_the_hook_and_the_language():
    assert check_unsupported_hooks([_frag('Prog', 'init')], 'Haskell', {'class', 'init'}) == [
        "'Prog:init': Haskell has no 'init' hook"
    ]


def test_reject_reports_every_offending_block_and_exits_1(capsys):
    frags = [_frag('Prog', 'init'), _frag('Prog', 'body'), _frag('Op', 'class')]
    with pytest.raises(SystemExit) as exc:
        reject_unsupported_hooks(frags, 'Haskell', {'class', 'init'}, stage='plcc-haskell-emit')
    assert exc.value.code == 1
    assert capsys.readouterr().err.splitlines() == [
        "plcc-haskell-emit: error: 'Prog:init': Haskell has no 'init' hook",
        "plcc-haskell-emit: error: 'Op:class': Haskell has no 'class' hook",
    ]


def test_reject_returns_when_all_hooks_are_supported():
    reject_unsupported_hooks([_frag('Prog', 'body')], 'JavaScript', {'class'}, stage='s')
