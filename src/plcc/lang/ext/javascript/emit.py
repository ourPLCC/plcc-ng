"""plcc-javascript-emit
    Emit a JavaScript interpreter from model JSON.

Usage:
    plcc-javascript-emit --output=DIR [options]

Options:
    --output=DIR            Directory to write output files into.
    -h --help               Show this message.
"""

import enum
import json
import shutil
import sys
from pathlib import Path

import jinja2
from plcc.build.remove import remove_tree_or_exit
from plcc.cli import parse_args

from plcc.verbose import VerboseContext, VERBOSE_OPTIONS
from plcc.lang.misplaced_hooks import reject_misplaced_hooks
from plcc.lang.reserved_words import reject_reserved_field_names
from plcc.lang.unsupported_hooks import reject_unsupported_hooks

from .reserved_words import RESERVED_WORDS

__doc__ = __doc__ + VERBOSE_OPTIONS

_DEFAULT_ENTRY_POINT = '_run'
_UNSUPPORTED_HOOKS = {'class'}

_START_JS = """\
const { Node } = require('./runtime/base');

class _Start extends Node {
    _run() {
        return String(this);
    }
}

module.exports = { _Start };
"""


class Events(enum.Enum):
    STARTED = "started"
    FINISHED = "finished"


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    args = parse_args(__doc__, argv)
    verbose = VerboseContext.from_args("plcc-javascript-emit", Events, args)
    output_dir = Path(args['--output'])
    verbose.emit(Events.STARTED, message=f'emitting to {output_dir}')

    model = json.load(sys.stdin)
    classes = model['classes']
    reject_reserved_field_names(classes, 'javascript', RESERVED_WORDS, stage='plcc-javascript-emit')
    section = _find_javascript_section(model)
    all_frags = section.get('fragments', []) if section else []
    reject_unsupported_hooks(all_frags, 'JavaScript', _UNSUPPORTED_HOOKS, stage='plcc-javascript-emit')
    reject_misplaced_hooks(all_frags, classes, stage='plcc-javascript-emit', abstract_init=False)

    output_dir.mkdir(parents=True, exist_ok=True)

    _copy_runtime(output_dir)

    start_class_name = model['start'][0].upper() + model['start'][1:]
    entry_point = _DEFAULT_ENTRY_POINT
    fragments_by_class = _group_fragments(all_frags)

    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(Path(__file__).parent / 'templates')),
        keep_trailing_newline=True,
    )
    class_template = env.get_template('class_file.js.jinja')
    main_template = env.get_template('main.js.jinja')

    for cls in classes:
        cls = dict(cls)
        if cls['name'] == start_class_name and cls['extends'] is None:
            cls['extends'] = '_Start'
        frags = fragments_by_class.get(cls['name'], [])
        content = class_template.render(
            cls=cls,
            top_fragments=[f for f in frags if f['kind'] == 'top'],
            import_fragments=[f for f in frags if f['kind'] == 'import'],
            init_fragments=[f for f in frags if f['kind'] == 'init'],
            body_fragments=[f for f in frags if f['kind'] == 'body'],
        )
        (output_dir / f"{cls['name']}.js").write_text(content)

    (output_dir / '_Start.js').write_text(_START_JS)

    for frag in all_frags:
        if frag['kind'] == 'file':
            (output_dir / f"{frag['class_name']}.js").write_text(frag['body'])

    main_content = main_template.render(classes=classes, entry_point=entry_point)
    (output_dir / 'main.js').write_text(main_content)

    verbose.emit(Events.FINISHED, message='done')


def _copy_runtime(output_dir):
    src = Path(__file__).parent / 'runtime'
    dst = output_dir / 'runtime'
    if dst.exists():
        remove_tree_or_exit(dst, stage='plcc-javascript-emit')
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns('*_test.py'))


def _find_javascript_section(model):
    for s in model.get('semantic_sections', []):
        if s.get('language', '').lower() == 'javascript':
            return s
    return None


def _group_fragments(fragments):
    groups = {}
    for frag in fragments:
        groups.setdefault(frag['class_name'], []).append(frag)
    return groups
