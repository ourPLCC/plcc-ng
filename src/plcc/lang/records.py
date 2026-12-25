"""Text for the records a generated interpreter sends on stdout.

Kept apart from printing and exiting so that every command showing these
records to a person shows the same text.
"""

_SPECIFICATION_ADVICE = "Fix the errors in your specification and re-run."

INTERPRETER_RECORD_KINDS = frozenset(
    {'result', 'error', 'runtime_error', 'specification_error'})


def _label(prefix, record):
    parts = [prefix]
    for field in ('type', 'message'):
        value = record.get(field)
        if value is not None and value != '':
            parts.append(str(value))
    return ': '.join(parts)


def interpreter_record_text(record):
    """Return the text to show for an interpreter record, or None if none.

    Raises ValueError for a record kind interpreters do not send.
    """
    kind = record.get('kind')
    if kind == 'result':
        return record.get('value')
    if kind == 'error':
        return record.get('message', '')
    if kind == 'runtime_error':
        return _label('Runtime error', record)
    if kind == 'specification_error':
        return _label('Specification error', record) + '\n' + _SPECIFICATION_ADVICE
    raise ValueError(f"unexpected record kind {kind!r}")
