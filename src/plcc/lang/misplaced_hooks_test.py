import pytest

from .misplaced_hooks import check_misplaced_hooks, reject_misplaced_hooks

CLASSES = [
    {'name': 'Prog', 'abstract': False, 'extends': None},
    {'name': 'Op', 'abstract': True, 'extends': None},
    {'name': 'AddOp', 'abstract': False, 'extends': 'Op'},
]


def _frag(class_name, kind):
    return {'class_name': class_name, 'kind': kind, 'body': ''}


def test_hooks_on_classes_that_take_them_give_no_errors():
    frags = [_frag('Prog', k) for k in ('top', 'import', 'class', 'init', 'body')]
    frags += [_frag('Op', k) for k in ('top', 'import', 'class', 'body')]
    frags += [_frag('AddOp', 'init'), _frag('Helper', 'file')]
    assert check_misplaced_hooks(frags, CLASSES, abstract_init=False) == []


@pytest.mark.parametrize('kind', ['top', 'import', 'class', 'init'])
def test_hook_on_a_name_not_in_the_grammar(kind):
    assert check_misplaced_hooks([_frag('Helper', kind)], CLASSES) == [
        f"'Helper:{kind}': 'Helper' is not a class in the grammar"
    ]


def test_file_on_a_class_in_the_grammar():
    assert check_misplaced_hooks([_frag('Prog', 'file')], CLASSES) == [
        "'Prog:file': 'Prog' is a class in the grammar; "
        "'file' is only for names that are not"
    ]


def test_init_on_an_abstract_class_depends_on_the_language():
    frags = [_frag('Op', 'init')]
    assert check_misplaced_hooks(frags, CLASSES) == []
    assert check_misplaced_hooks(frags, CLASSES, abstract_init=False) == [
        "'Op:init': 'Op' is abstract, so it has no generated constructor"
    ]


def test_reject_reports_every_offending_block_and_exits_1(capsys):
    frags = [_frag('Helper', 'import'), _frag('Prog', 'body'), _frag('Prog', 'file')]
    with pytest.raises(SystemExit) as exc:
        reject_misplaced_hooks(frags, CLASSES, stage='plcc-x-emit')
    assert exc.value.code == 1
    assert capsys.readouterr().err.splitlines() == [
        "plcc-x-emit: error: 'Helper:import': 'Helper' is not a class in the grammar",
        "plcc-x-emit: error: 'Prog:file': 'Prog' is a class in the grammar; "
        "'file' is only for names that are not",
    ]


def test_reject_returns_when_all_hooks_are_placed_well():
    reject_misplaced_hooks([_frag('Prog', 'body')], CLASSES, stage='s')
