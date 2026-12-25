import enum
import json
import os
import re
import subprocess
import sys

from docopt import DocoptExit
from plcc.cli import parse_args

from plcc.verbose import VerboseContext, DIAGNOSTICS_OPTIONS
from plcc.version import get_version
from plcc.build import OUTPUT_DIR
from plcc.build.spec import read_spec
from plcc.cmd.spec import SPEC_OPTION, validate_spec_flag, spec_flag_for_child
from plcc.lang.records import INTERPRETER_RECORD_KINDS, interpreter_record_text
from .pipeline import TreePipeline, print_parse_error, split_committed
from .output import print_banner, print_user_error
from .source_runner import SourceRunner

__doc__ = """plcc-rep
    REPL — read, eval, print loop for a PLCC spec.

Usage:
    plcc-rep [options] [SOURCE ...]

Arguments:
    SOURCE      Source files to evaluate. Omit, or pass -, to enter interactive mode.

Options:
    -h --help               Show this message.
""" + SPEC_OPTION + """\

Output:
    -b --banner             Show the version and spec banner on stderr.
""" + DIAGNOSTICS_OPTIONS


class Events(enum.Enum):
    STARTED = "started"
    FINISHED = "finished"


class RepHandler:
    def __init__(self, spec_path, ll1_path, interpreter, verbose_format,
                 child_flags=None, verbose=None):
        self._pipeline = TreePipeline(spec_path, ll1_path, child_flags, verbose=verbose)
        self._interpreter = interpreter
        self._verbose_format = verbose_format

    def feed(self, content, source, eof=False):
        items = self._pipeline.run(content, eof, source=source)
        if items is None:
            return b"" if eof else content
        dispatch, remainder = split_committed(items, content, eof)
        for record, raw in dispatch:
            if record.get("kind") == "error":
                print_parse_error(record, default_stage="plcc-rep")
                break
            elif record.get("kind") == "tree":
                try:
                    self._interpreter.stdin.write(raw + b'\n')
                    self._interpreter.stdin.flush()
                except BrokenPipeError:
                    print('plcc-rep: interpreter exited unexpectedly', file=sys.stderr)
                    sys.exit(1)
                _read_response(self._interpreter.stdout, self._interpreter, self._verbose_format)
        return remainder


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    try:
        args = parse_args(__doc__, argv)
    except DocoptExit as e:
        print(str(e), file=sys.stderr)
        print(file=sys.stderr)
        print("Run 'plcc-rep --help' for more information.", file=sys.stderr)
        sys.exit(1)
    banner = args["--banner"]
    verbose = VerboseContext.from_args("plcc-rep", Events, args)
    sources = args['SOURCE']
    verbose_format = args['--verbose-format'] or 'text'

    validate_spec_flag('plcc-rep', args)

    verbose.emit(Events.STARTED, message='starting')
    child_flags = verbose.child_flags_for_orchestrator(min_level=0)

    make_result = subprocess.run(
        ['plcc-make']
        + spec_flag_for_child(args)
        + child_flags,
        stderr=subprocess.PIPE,
    )
    if make_result.stderr:
        events = verbose.parse_child_events(make_result.stderr.decode('utf-8', errors='replace'))
        verbose.reformat_child_events(events)
    if make_result.returncode != 0:
        sys.exit(make_result.returncode)

    spec_path = os.path.join(OUTPUT_DIR, 'spec.json')
    ll1_path = os.path.join(OUTPUT_DIR, 'll1.json')

    with open(spec_path) as f:
        spec = json.load(f)

    language = _resolve_language(spec)
    try:
        _validate_language_name(language)
    except ValueError as e:
        print(f"plcc-rep: {e}", file=sys.stderr)
        sys.exit(1)
    if banner:
        print_banner(
            get_version(),
            os.path.abspath(read_spec(OUTPUT_DIR)),
            language=language,
        )
    output_dir = os.path.join(OUTPUT_DIR, language)

    interpreter = subprocess.Popen(
        ['plcc-lang-run', f'--target={language}', f'--output={output_dir}'],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=None,
    )
    _wait_for_ready(interpreter)

    try:
        handler = RepHandler(
            spec_path=spec_path,
            ll1_path=ll1_path,
            interpreter=interpreter,
            verbose_format=verbose_format,
            child_flags=child_flags,
            verbose=verbose,
        )
        runner = SourceRunner()
        runner.run(sources, handler)
    finally:
        try:
            interpreter.stdin.close()
        except BrokenPipeError:
            pass
        interpreter.wait()

    verbose.emit(Events.FINISHED, message='done')


def _validate_language_name(name):
    if not name or '..' in name or '/' in name or '\\' in name:
        raise ValueError(
            f"Invalid language name '{name}'. "
            "Language names must not contain path separators."
        )


def _resolve_language(spec):
    section = spec.get('semantics')
    if not section:
        print("plcc-rep: no semantic section found in spec.", file=sys.stderr)
        sys.exit(1)
    return section['language']


def _read_response(stdout, interpreter, verbose_format):
    while True:
        raw = stdout.readline()
        if not raw:
            rc = interpreter.poll()
            if rc is not None and (rc < 0 or rc == 130):
                sys.exit(130)
            print('plcc-rep: interpreter exited unexpectedly', file=sys.stderr)
            sys.exit(1)
        line = raw.decode('utf-8', errors='replace').rstrip('\n')
        record = _parse_record(line)
        if record is None:
            split = _split_trailing_record(line)
            if split is None:
                print(line)
                continue
            stray, record = split
            print(stray)
        _render_record(record, verbose_format)
        return


_OBJECT_START = re.compile(r'\{\s*"')


def _parse_record(line):
    try:
        record = json.loads(line)
    except (ValueError, RecursionError):
        # Not only JSONDecodeError: json raises a plain ValueError for a very
        # long integer, and RecursionError for very deep nesting.
        return None
    if not isinstance(record, dict) or 'kind' not in record:
        return None
    return record


def _split_trailing_record(line):
    """Split a line into the text before its record, and the record.

    Return None if the line does not end in a record of a known kind.

    Runtimes write each record as one complete line, so text a semantic
    action printed without a newline can only come before the record.
    """
    line = line.rstrip()  # a record may end in \r\n
    last_kind = line.rfind('"kind"')
    if last_kind == -1 or not line.endswith('}'):
        return None
    decoder = json.JSONDecoder()
    # Only one object can end the line. Searching from the right, starting at
    # the last "kind", finds it without first parsing everything before it.
    starts = [m.start() for m in _OBJECT_START.finditer(line, 0, last_kind + 1)]
    for start in reversed(starts):
        try:
            record, end = decoder.raw_decode(line, start)
        except RecursionError:
            # Any object further left that reached the end would hold this one.
            return None
        except ValueError:
            continue
        if end == len(line):
            kind = record.get('kind')
            if isinstance(kind, str) and kind in INTERPRETER_RECORD_KINDS:
                return line[:start], record
            return None
    return None


def _wait_for_ready(interpreter):
    raw = interpreter.stdout.readline()
    if not raw:
        print_user_error("Specification error: interpreter failed to start.")
        print_user_error("Fix the errors in your specification and re-run.")
        sys.exit(1)
    try:
        record = json.loads(raw.decode('utf-8', errors='replace'))
        if record.get('kind') == 'ready':
            return
    except (json.JSONDecodeError, AttributeError):
        pass
    print_user_error(f"plcc-ng error: unexpected startup output from interpreter: {raw!r}")
    print_user_error("Please report this at https://github.com/ourPLCC/plcc-ng/issues.")
    sys.exit(1)


def _render_record(record, verbose_format):
    if verbose_format == 'json':
        print(json.dumps(record))
        return
    kind = record.get('kind')
    try:
        text = interpreter_record_text(record)
    except ValueError:
        print_user_error(f"plcc-ng error: unexpected record kind '{kind}': {record}")
        print_user_error("Please report this at https://github.com/ourPLCC/plcc-ng/issues.")
        sys.exit(1)
    if text is None:
        return
    if kind == 'result':
        print(text)
    else:
        print_user_error(text)
    if kind == 'specification_error':
        sys.exit(1)
