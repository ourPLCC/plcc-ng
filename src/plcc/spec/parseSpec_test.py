import pytest

from .parseSpec import parseSpec
from .MisplacedBlockError import MisplacedBlockError
from .MultipleSemanticsError import MultipleSemanticsError
from .rough.UnclosedBlockError import UnclosedBlockError


def test_rough_errors_are_returned():
    _, errors = parseSpec("token NUM '\\d+'\n%\n<a> ::= NUM\n%\nPython\n%%%\nhi")
    assert any(isinstance(e, UnclosedBlockError) for e in errors)


def test_lex_only():
    spec, errors = parseSpec("token A 'a'\nskip B 'b'\n")
    assert len(spec.lexical) == 2
    assert len(spec.syntax) == 0
    assert spec.semantics is None


def test_lexical_and_syntax_only():
    spec, errors = parseSpec(
        "token A 'a'\nskip B 'b'\n%\n<a> ::= A <b>\n<b> ::= B\n"
    )
    assert len(spec.lexical) == 2
    assert len(spec.syntax) == 2
    assert spec.semantics is None


def test_full_with_single_semantic_section():
    s = '''\
token A 'a'
skip B 'b'
%
<a> ::= A <b>
<b> ::= B
%
Python
A
%%%
Hi
%%%
'''
    spec, errors = parseSpec(s)
    assert errors == []
    assert len(spec.lexical) == 2
    assert len(spec.syntax) == 2
    assert spec.semantics is not None
    assert spec.semantics.language == 'Python'


def test_multiple_semantic_sections_produces_error():
    s = '''\
token A 'a'
%
<a> ::= A
%
Python
%%%
one
%%%
%
Java
%%%
two
%%%
'''
    spec, errors = parseSpec(s)
    assert any(isinstance(e, MultipleSemanticsError) for e in errors)


def test_multiple_semantic_sections_returns_first_section():
    s = '''\
token A 'a'
%
<a> ::= A
%
Python
%
Java
'''
    spec, errors = parseSpec(s)
    assert spec.semantics is not None
    assert spec.semantics.language == 'Python'


def test_missing_language_declaration_produces_error():
    s = "token A 'a'\n%\n<a> ::= A\n%\n"
    spec, errors = parseSpec(s)
    assert len(errors) > 0
    assert spec.semantics is None


def _misplaced(errors):
    return [
        (e.line.file, e.line.number, e.column)
        for e in errors
        if isinstance(e, MisplacedBlockError)
    ]


def test_block_in_lexical_section_is_an_error():
    spec, errors = parseSpec("token A 'a'\n%%%\nhi\n%%%\ntoken B 'b'\n", file='f')
    assert _misplaced(errors) == [('f', 2, 1)]
    assert len(errors) == 1
    assert len(spec.lexical) == 2


def test_block_at_start_of_file_is_an_error():
    _, errors = parseSpec("%%%\nhi\n%%%\ntoken A 'a'\n", file='f')
    assert _misplaced(errors) == [('f', 1, 1)]


def test_block_in_syntactic_section_is_an_error():
    spec, errors = parseSpec(
        "token A 'a'\n%\n<a> ::= A\n%%%\nhi\n%%%\n<b> ::= A\n", file='f')
    assert _misplaced(errors) == [('f', 4, 1)]
    assert len(errors) == 1
    assert len(spec.syntax) == 2


def test_block_at_start_of_syntactic_section_is_an_error():
    _, errors = parseSpec("token A 'a'\n%\n%%%\nhi\n%%%\n<a> ::= A\n", file='f')
    assert _misplaced(errors) == [('f', 3, 1)]


def test_misplaced_blocks_are_reported_in_order_with_other_errors():
    _, errors = parseSpec("bogus\n%%%\nhi\n%%%\nbogus\n", file='f')
    assert [e.line.number for e in errors] == [1, 2, 5]


def test_misplaced_block_from_included_file_points_at_that_file(tmp_path):
    included = tmp_path / 'inc.plcc'
    included.write_text("# comment\n%%%\nhi\n%%%\n")
    _, errors = parseSpec("%include inc.plcc\n", file=str(tmp_path / 'spec.plcc'))
    assert _misplaced(errors) == [(str(included), 2, 1)]


def test_misplaced_block_error_says_where_blocks_belong():
    _, errors = parseSpec("%%%\nhi\n%%%\n", file='f')
    assert 'belong in the semantic section' in errors[0].kind
