import json
import subprocess
import sys

from .output import print_user_error


def location_str(source):
    file = source.get("file", "")
    line = source.get("line")
    col = source.get("column")
    if line is None or col is None:
        return None
    if file and file not in ("-", "<stdin>", ""):
        return f"{file}:{line}:{col}"
    return f"-:{line}:{col}"


def print_parse_error(record, default_stage):
    src = record.get("source", {})
    message = record.get("message", "error")
    stage = record.get("stage", default_stage)
    loc = location_str(src)
    prefix = f"{stage}: {loc}" if loc else stage
    print_user_error(f"{prefix}: error: {message}")


def slice_from_source(content, source):
    """Return content from the 1-based (line, column) in source to the end.

    Returns all of content when source lacks position info, so the caller
    holds the whole buffer rather than losing input."""
    if not source or "line" not in source or "column" not in source:
        return content
    text = content.decode("utf-8", errors="replace")
    lines = text.split("\n")
    line = source["line"]
    column = source["column"]
    offset = sum(len(l) + 1 for l in lines[: line - 1]) + (column - 1)
    return text[offset:].encode("utf-8")


def split_committed(items, content, eof):
    """Split pipeline.run() output into records to dispatch and bytes to retain.

    items     — list of (record, raw) pairs from TreePipeline.run().
    content   — the buffer that produced these records.
    eof       — True to force-submit (commit everything, retain nothing).

    Returns (dispatch_items, remainder_bytes).
    """
    if eof:
        dispatch = [(r, raw) for (r, raw) in items if r.get("kind") != "hold"]
        return dispatch, b""

    last = items[-1][0]
    if last.get("kind") == "hold":
        # Trailing complete-but-extensible sentence: hold the tree before it.
        return items[:-2], slice_from_source(content, last.get("source", {}))
    if last.get("kind") == "error" and last.get("found") == "eof":
        # Trailing incomplete fragment: commit leading trees, hold the fragment.
        return items[:-1], slice_from_source(content, last.get("start", {}))
    # Trailing is a final tree or a genuine error: commit everything.
    return items, b""


class TreePipeline:
    """Runs plcc-tokens | plcc-trees and classifies the output."""

    def __init__(self, spec_path, ll1_path, child_flags=None, trees_flags=None, verbose=None):
        self._spec_path = spec_path
        self._ll1_path = ll1_path
        self._child_flags = child_flags or []
        self._trees_flags = trees_flags if trees_flags is not None else self._child_flags
        self._verbose = verbose

    def run(self, content, eof=False, source="-"):
        """Run the pipeline over content, reporting locations as being in source.

        Returns None  — need more input (no records, or only EOF errors with eof=False).
        Returns list  — list of (record_dict, raw_bytes) pairs ready to dispatch.
        """
        stderr_mode = subprocess.PIPE if self._verbose else None
        tokens_proc = subprocess.Popen(
            ["plcc-tokens", self._spec_path,
             f"--source-name={source}", "-"] + self._child_flags,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr_mode,
        )
        tree_proc = subprocess.Popen(
            ["plcc-trees", f"--ll1={self._ll1_path}", "--hold-markers"] + self._trees_flags,
            stdin=tokens_proc.stdout,
            stdout=subprocess.PIPE,
            stderr=stderr_mode,
        )
        tokens_proc.stdout.close()
        tokens_proc.stdin.write(content)
        tokens_proc.stdin.close()
        tree_out, tree_err = tree_proc.communicate()
        tokens_proc.wait()
        if self._verbose:
            # Note: if tokens_proc wrote >64 KB to stderr before tree_proc.communicate()
            # drained it, this read could deadlock. Verbose output is a handful of JSON
            # lines (~300 bytes per run), so this is not a practical risk.
            tokens_err = tokens_proc.stderr.read()

        records = []
        raws = []
        for raw in tree_out.splitlines():
            raw = raw.strip()
            if not raw:
                continue
            records.append(json.loads(raw))
            raws.append(raw)

        if not records:
            return None  # suppress events: pipeline will re-run with more input

        any_tree = any(r.get("kind") == "tree" for r in records)
        any_genuine_error = any(
            r.get("kind") == "error" and r.get("found") != "eof"
            for r in records
        )
        only_eof_errors = not any_tree and not any_genuine_error

        if only_eof_errors and not eof:
            return None  # suppress events: pipeline will re-run with more input

        if self._verbose:
            # tokens runs upstream; concatenate in pipeline order for roughly
            # chronological display
            combined = tokens_err + tree_err
            events = self._verbose.parse_child_events(
                combined.decode("utf-8", errors="replace")
            )
            self._verbose.reformat_child_events(events)

        return list(zip(records, raws))
