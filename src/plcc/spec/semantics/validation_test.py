import pytest

from .. import rough
from .InvalidClassNameError import InvalidClassNameError
from .parse_semantic_spec import parse_semantic_spec
from .UndefinedBlockError import UndefinedBlockError
from .UndefinedTargetLocatorError import UndefinedTargetLocatorError
from .UnknownHookError import UnknownHookError
from .validation import validate_semantic_spec


def test_no_code_fragments_no_errors():
    spec = parse('%\nJava\n')
    errors = validate_semantic_spec(spec)
    assert len(errors) == 0

def test_valid_and_invalid_names():
    spec = parse('''\
%
Java
Valid
%%%
%%%
invalid
%%%
%%%
''')
    errors = validate_semantic_spec(spec)
    assert isinstance(errors[0], InvalidClassNameError)

def test_invalid_undefined_target_locator():
    spec = parse('''\
%
Java
%%%
%%%
''')
    errors = validate_semantic_spec(spec)
    assert isinstance(errors[0], UndefinedTargetLocatorError)

def test_invalid_block_and_target_locator_order():
    spec = parse('''\
%
Java
%%%
%%%
Class
''')
    errors = validate_semantic_spec(spec)
    assert isinstance(errors[0], UndefinedTargetLocatorError)
    assert isinstance(errors[1], UndefinedBlockError)

def test_undefined_block_error_multiple_code_fragments():
    spec = parse('''\
%
Java
Class
AnotherClass
%%%
%%%
''')
    errors = validate_semantic_spec(spec)
    assert isinstance(errors[0], UndefinedBlockError)

def test_undefined_block_error_single_code_fragment():
    spec = parse('''\
%
Java
Class
''')
    errors = validate_semantic_spec(spec)
    assert isinstance(errors[0], UndefinedBlockError)

def test_valid_names_no_errors():
    assertValidClassNames(["Class","CLASS","C_lass_","C123","C", "ClaSs", "C_la55"])

def test_multiple_errors_all_counted():
    assertInvalidClassNames([
        "123StartsWithNumbers", "notuppercase", "InvalidChar`", "Invalid space",
        "White Space", "12MustStartUppercase", "startsLowerCase"])

def assertValidClassNames(names: list[str]):
    for name in names:
        assertValidClassName(name)

def assertValidClassName(name: str):
    spec = parse(f'''\
%
Java
{name}
%%%
%%%
''')
    errors = validate_semantic_spec(spec)
    assert len(errors) == 0

def assertInvalidClassNames(names: list[str]):
    for name in names:
        assertInvalidClassName(name)

def assertInvalidClassName(name: str):
    spec = parse(f'''\
%
Java
{name}
%%%
%%%
''')
    errors = validate_semantic_spec(spec)
    assert isinstance(errors[0], InvalidClassNameError)

def parse(string):
    rough_, errors = rough.parseRough(string)
    spec =  parse_semantic_spec(rough_)
    return spec


@pytest.mark.parametrize('hook', ['top', 'import', 'class', 'init', 'body', 'file'])
def test_known_hooks_give_no_errors(hook):
    assert validate_semantic_spec(parse(f'%\nJava\nProg:{hook}\n%%%\n%%%\n')) == []


def test_unknown_hook_error_points_at_the_hook_and_lists_the_known_ones():
    errors = validate_semantic_spec(parse('%\nJava\nProg:imprt # typo\n%%%\n%%%\n'))
    assert [type(e) for e in errors] == [UnknownHookError]
    assert errors[0].line.string.startswith('Prog:imprt')
    assert errors[0].column == 6
    assert errors[0].message == (
        "unknown hook 'imprt' — must be one of: top, import, class, init, body, file"
    )


def test_every_unknown_hook_is_reported():
    errors = validate_semantic_spec(
        parse('%\nJava\nProg:imprt\n%%%\n%%%\nHelper:foo\n%%%\n%%%\n'))
    assert [type(e) for e in errors] == [UnknownHookError, UnknownHookError]
