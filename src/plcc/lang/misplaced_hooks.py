import sys


def check_misplaced_hooks(fragments, classes, abstract_init=True):
    """Return one message per fragment whose hook its target class cannot take.

    abstract_init: whether the language renders 'init' on an abstract class.
    """
    abstract = {cls['name']: cls['abstract'] for cls in classes}
    errors = []
    for frag in fragments:
        name, kind = frag['class_name'], frag['kind']
        if kind == 'file':
            problem = (
                f"'{name}' is a class in the grammar; "
                "'file' is only for names that are not"
            ) if name in abstract else None
        elif name not in abstract:
            problem = f"'{name}' is not a class in the grammar"
        elif kind == 'init' and abstract[name] and not abstract_init:
            problem = f"'{name}' is abstract, so it has no generated constructor"
        else:
            problem = None
        if problem:
            errors.append(f"'{name}:{kind}': {problem}")
    return errors


def reject_misplaced_hooks(fragments, classes, stage, abstract_init=True):
    """Print each misplaced hook to stderr and exit(1) if any are found."""
    errors = check_misplaced_hooks(fragments, classes, abstract_init)
    if errors:
        for error in errors:
            print(f"{stage}: error: {error}", file=sys.stderr)
        sys.exit(1)
