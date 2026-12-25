import io
import json

import pytest

from .emit import main as run_main


def _run_emit(monkeypatch, tmp_path, model):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(model)))
    run_main([f'--output={tmp_path}'])


def _minimal_model():
    return {
        "start": "prog",
        "classes": [
            {
                "name": "Prog",
                "extends": None,
                "abstract": False,
                "rule_name": "prog",
                "fields": [{"name": "expr", "type": "Expr", "is_list": False}],
            },
            {
                "name": "Expr",
                "extends": None,
                "abstract": True,
                "rule_name": "expr",
                "fields": [],
            },
            {
                "name": "NumExpr",
                "extends": "Expr",
                "abstract": False,
                "rule_name": "NumExpr",
                "fields": [{"name": "num", "type": "Token", "is_list": False}],
            },
        ],
        "semantic_sections": [],
    }


def test_emit_writes_cabal_file(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    assert (tmp_path / 'interpreter.cabal').exists()


def test_cabal_file_contains_executable(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'interpreter.cabal').read_text()
    assert 'executable interpreter' in text


def test_cabal_file_contains_aeson_dep(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'interpreter.cabal').read_text()
    assert 'aeson' in text


def test_cabal_file_lists_token_module(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'interpreter.cabal').read_text()
    assert 'Token' in text


def test_cabal_file_lists_language_error_module(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'interpreter.cabal').read_text()
    assert 'LanguageError' in text.split('other-modules:')[1].splitlines()[0]


def test_emit_copies_token_hs(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    assert (tmp_path / 'Token.hs').exists()


def test_token_hs_contains_token_module(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Token.hs').read_text()
    assert 'module Token' in text


def test_emit_copies_language_error_hs(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    assert (tmp_path / 'LanguageError.hs').exists()


def test_language_error_hs_contains_module(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'LanguageError.hs').read_text()
    assert 'module LanguageError' in text


def test_emit_writes_module_for_abstract_rule(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    assert (tmp_path / 'Expr.hs').exists()


def test_abstract_module_contains_data_declaration(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Expr.hs').read_text()
    assert 'data Expr' in text


def test_abstract_module_contains_concrete_constructor(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Expr.hs').read_text()
    assert 'NumExpr' in text


def test_concrete_constructor_has_token_field(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Expr.hs').read_text()
    assert 'num :: Token' in text


def test_generated_module_imports_language_error(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Expr.hs').read_text()
    assert 'import LanguageError' in text


def test_generated_module_imports_throw(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Expr.hs').read_text()
    assert 'import Control.Exception (throw)' in text


def test_emit_writes_module_for_lone_concrete(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    assert (tmp_path / 'Prog.hs').exists()


def test_lone_concrete_module_contains_data_declaration(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Prog.hs').read_text()
    assert 'data Prog' in text


def test_lone_concrete_field_uses_class_type(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Prog.hs').read_text()
    assert 'expr :: Expr' in text


def test_all_types_derive_show_and_eq(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    for path in [tmp_path / 'Expr.hs', tmp_path / 'Prog.hs']:
        text = path.read_text()
        assert 'deriving (Show, Eq)' in text


def test_abstract_module_has_from_json_instance(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Expr.hs').read_text()
    assert 'instance FromJSON Expr' in text


def test_from_json_matches_on_rule_name(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Expr.hs').read_text()
    assert '"NumExpr"' in text


def test_from_json_matches_constructor_by_sorted_field_names(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Expr.hs').read_text()
    assert '["num"]' in text
    assert 'NumExpr' in text


def test_lone_concrete_has_from_json_instance(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Prog.hs').read_text()
    assert 'instance FromJSON Prog' in text


def test_from_json_uses_parse_field(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Expr.hs').read_text()
    assert 'parseField' in text


def test_from_json_parses_children_as_pairs(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Expr.hs').read_text()
    assert 'parseChildren' in text


def test_list_field_uses_bracket_type(monkeypatch, tmp_path):
    model = {
        "start": "stmts",
        "classes": [
            {
                "name": "Stmts",
                "extends": None,
                "abstract": False,
                "rule_name": "stmts",
                "fields": [{"name": "items", "type": "Token", "is_list": True}],
            }
        ],
        "semantic_sections": [],
    }
    _run_emit(monkeypatch, tmp_path, model)
    text = (tmp_path / 'Stmts.hs').read_text()
    assert 'items :: [Token]' in text


def _model_with_fragments(fragment_list):
    model = _minimal_model()
    model['semantic_sections'] = [{'language': 'haskell', 'fragments': fragment_list}]
    return model


def test_top_fragment_appears_before_module_declaration(monkeypatch, tmp_path):
    model = _model_with_fragments([
        {'class_name': 'Expr', 'kind': 'top', 'body': '{-# LANGUAGE OverloadedStrings #-}'}
    ])
    _run_emit(monkeypatch, tmp_path, model)
    text = (tmp_path / 'Expr.hs').read_text()
    top_pos = text.index('{-# LANGUAGE')
    module_pos = text.index('module Expr')
    assert top_pos < module_pos


def test_import_fragment_appears_after_generated_imports(monkeypatch, tmp_path):
    model = _model_with_fragments([
        {'class_name': 'Expr', 'kind': 'import', 'body': 'import Data.Map (Map)'}
    ])
    _run_emit(monkeypatch, tmp_path, model)
    text = (tmp_path / 'Expr.hs').read_text()
    assert 'import Data.Map (Map)' in text
    token_pos = text.index('import Token')
    map_pos = text.index('import Data.Map (Map)')
    assert token_pos < map_pos


def test_body_fragment_appears_after_from_json(monkeypatch, tmp_path):
    model = _model_with_fragments([
        {'class_name': 'Expr', 'kind': 'body',
         'body': '_run :: Expr -> String\n_run (NumExpr t) = lexeme t'}
    ])
    _run_emit(monkeypatch, tmp_path, model)
    text = (tmp_path / 'Expr.hs').read_text()
    assert '_run :: Expr -> String' in text
    from_json_pos = text.index('instance FromJSON Expr')
    body_pos = text.index('_run :: Expr -> String')
    assert from_json_pos < body_pos


def test_file_fragment_is_written_verbatim(monkeypatch, tmp_path):
    body = '-- helpers\nmodule Helper where\n'
    model = _model_with_fragments([
        {'class_name': 'Helper', 'kind': 'file', 'body': body}
    ])
    _run_emit(monkeypatch, tmp_path, model)
    assert (tmp_path / 'Helper.hs').read_text() == body


def test_default_run_generated_when_start_has_no_body_fragment(monkeypatch, tmp_path):
    # _minimal_model() start is 'prog' → start module is 'Prog'
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Prog.hs').read_text()
    assert '_run :: Prog -> String' in text
    assert '_run = show' in text


def test_default_run_not_generated_when_user_provides_it(monkeypatch, tmp_path):
    model = _model_with_fragments([
        {'class_name': 'Prog', 'kind': 'body',
         'body': '_run :: Prog -> String\n_run (Prog e) = show e'}
    ])
    _run_emit(monkeypatch, tmp_path, model)
    text = (tmp_path / 'Prog.hs').read_text()
    # User's _run is present; default '_run = show' must not be added
    assert text.count('_run') >= 1
    assert '_run = show' not in text


def test_default_run_not_added_to_non_start_modules(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Expr.hs').read_text()
    assert '_run = show' not in text


def test_emit_writes_main_hs(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    assert (tmp_path / 'Main.hs').exists()


def test_main_hs_imports_start_module(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Main.hs').read_text()
    assert 'import Prog' in text


def test_main_hs_calls_run_on_start_type(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Main.hs').read_text()
    assert '_run' in text
    assert 'Prog' in text


def test_main_hs_outputs_json_result_line(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Main.hs').read_text()
    assert '"result"' in text or 'result' in text


def test_main_hs_outputs_json_error_line(monkeypatch, tmp_path):
    _run_emit(monkeypatch, tmp_path, _minimal_model())
    text = (tmp_path / 'Main.hs').read_text()
    assert '"error"' in text or 'error' in text


def test_duplicate_record_fields_pragma_emitted(monkeypatch, tmp_path):
    model = _minimal_model()
    _run_emit(monkeypatch, tmp_path, model)
    content = (tmp_path / 'Expr.hs').read_text()
    assert '{-# LANGUAGE DuplicateRecordFields, OverloadedStrings #-}' in content


def test_emit_raises_on_fragment_with_concrete_alternative_name(monkeypatch, tmp_path):
    # NumExpr extends Expr (abstract) in _minimal_model(), so it's a concrete alternative
    model = _model_with_fragments([
        {'class_name': 'NumExpr', 'kind': 'body', 'body': '-- code'}
    ])
    with pytest.raises(SystemExit):
        _run_emit(monkeypatch, tmp_path, model)


def test_write_main_contains_language_error(tmp_path):
    from .emit import _write_main
    _write_main("Program", {}, tmp_path)
    main_hs = (tmp_path / 'Main.hs').read_text()
    assert 'LanguageError' in main_hs


def test_write_main_imports_language_error_module(tmp_path):
    from .emit import _write_main
    _write_main("Program", {}, tmp_path)
    main_hs = (tmp_path / 'Main.hs').read_text()
    assert 'import LanguageError' in main_hs


def test_write_main_does_not_define_language_error_inline(tmp_path):
    from .emit import _write_main
    _write_main("Program", {}, tmp_path)
    main_hs = (tmp_path / 'Main.hs').read_text()
    assert 'newtype LanguageError' not in main_hs


def test_write_main_contains_ready_signal(tmp_path):
    from .emit import _write_main
    _write_main("Program", {}, tmp_path)
    main_hs = (tmp_path / 'Main.hs').read_text()
    assert '"ready"' in main_hs


def test_write_main_contains_specification_error(tmp_path):
    from .emit import _write_main
    _write_main("Program", {}, tmp_path)
    main_hs = (tmp_path / 'Main.hs').read_text()
    assert 'specification_error' in main_hs


def test_write_main_contains_runtime_error(tmp_path):
    from .emit import _write_main
    _write_main("Program", {}, tmp_path)
    main_hs = (tmp_path / 'Main.hs').read_text()
    assert 'runtime_error' in main_hs


def test_write_main_runtime_error_type_is_not_show_e(tmp_path):
    from .emit import _write_main
    _write_main("Program", {}, tmp_path)
    main_hs = (tmp_path / 'Main.hs').read_text()
    assert '"type" .= show e' not in main_hs


def test_emit_rejects_field_name_colliding_with_reserved_word(tmp_path, monkeypatch, capsys):
    model = _minimal_model()
    model['classes'][0]['fields'] = [{"name": "type", "type": "Token", "is_list": False}]
    with pytest.raises(SystemExit) as exc_info:
        _run_emit(monkeypatch, tmp_path, model)
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert 'plcc-haskell-emit: error:' in captured.err
    assert "field 'type'" in captured.err
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('kind', ['class', 'init'])
def test_emit_rejects_unsupported_hook(tmp_path, monkeypatch, capsys, kind):
    model = _model_with_fragments([{'class_name': 'Prog', 'kind': kind, 'body': 'X'}])
    output_dir = tmp_path / 'out'
    with pytest.raises(SystemExit) as exc_info:
        _run_emit(monkeypatch, output_dir, model)
    assert exc_info.value.code == 1
    assert capsys.readouterr().err == (
        f"plcc-haskell-emit: error: 'Prog:{kind}': Haskell has no '{kind}' hook\n"
    )
    assert not output_dir.exists()


def test_unsupported_hook_on_concrete_alternative_reports_the_hook(tmp_path, monkeypatch, capsys):
    model = _model_with_fragments([{'class_name': 'NumExpr', 'kind': 'init', 'body': 'X'}])
    with pytest.raises(SystemExit):
        _run_emit(monkeypatch, tmp_path / 'out', model)
    err = capsys.readouterr().err
    assert "has no 'init' hook" in err
    assert 'as the fragment class name instead' not in err


@pytest.mark.parametrize('class_name', ['Prog', 'NumExpr'])
def test_emit_rejects_file_hook_on_grammar_class(tmp_path, monkeypatch, capsys, class_name):
    model = _model_with_fragments([{'class_name': class_name, 'kind': 'file', 'body': 'X'}])
    output_dir = tmp_path / 'out'
    with pytest.raises(SystemExit) as exc_info:
        _run_emit(monkeypatch, output_dir, model)
    assert exc_info.value.code == 1
    assert capsys.readouterr().err == (
        f"plcc-haskell-emit: error: '{class_name}:file': '{class_name}' is a class "
        "in the grammar; 'file' is only for names that are not\n"
    )
    assert not output_dir.exists()
