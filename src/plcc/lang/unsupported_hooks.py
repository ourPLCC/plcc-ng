import sys


def check_unsupported_hooks(fragments, language, unsupported):
    """Return one message per fragment whose hook the language does not have."""
    return [
        f"'{frag['class_name']}:{frag['kind']}': "
        f"{language} has no '{frag['kind']}' hook"
        for frag in fragments
        if frag['kind'] in unsupported
    ]


def reject_unsupported_hooks(fragments, language, unsupported, stage):
    """Print each unsupported hook to stderr and exit(1) if any are found."""
    errors = check_unsupported_hooks(fragments, language, unsupported)
    if errors:
        for error in errors:
            print(f"{stage}: error: {error}", file=sys.stderr)
        sys.exit(1)
