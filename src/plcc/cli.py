import contextlib
import io
import re
import sys

from docopt import DocoptExit, docopt, parse_options

_OPTIONS = "[options]"
_OPTIONS_COUNTING_V = "[-v ...] [options]"


def parse_args(doc, argv):
    """Parse argv by doc, letting -v repeat wherever doc describes it.

    docopt counts a repeated flag only if the usage pattern repeats it, so
    docopt gets a copy of doc that does. Help and errors show doc as written.
    """
    try:
        # Only --help makes docopt print, and it would print the copy.
        with contextlib.redirect_stdout(io.StringIO()):
            return docopt(_let_v_repeat(doc), argv)
    except DocoptExit as e:
        msg = str(e).replace(_OPTIONS_COUNTING_V, _OPTIONS)
        _reformat_if_cryptic(msg, doc)
        raise SystemExit(msg)
    except SystemExit:
        print(doc.strip("\n"))
        raise


def _let_v_repeat(doc):
    if not any(o.short == "-v" for o in parse_options(doc)):
        return doc
    return doc.replace(_OPTIONS, _OPTIONS_COUNTING_V, 1)


def _reformat_if_cryptic(msg, doc):
    m = re.search(r"Option\(([^)]+)\)", msg)
    if not m:
        return
    parts = [p.strip().strip("'") for p in m.group(1).split(",")]
    short, long_ = parts[0], parts[1]
    opt = long_ if long_ != "None" else short
    opts = parse_options(doc)
    known = {o.short for o in opts if o.short} | {o.longer for o in opts if o.longer}
    kind = "duplicate" if (short in known or long_ in known) else "unrecognized"
    usage = re.search(r"(Usage:.*)", msg, re.DOTALL)
    usage_str = usage.group(1) if usage else ""
    print(f"error: {kind} option '{opt}'\n{usage_str}", file=sys.stderr)
    raise SystemExit(1)
