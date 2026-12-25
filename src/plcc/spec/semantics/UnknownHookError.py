from ..SpecError import SpecError


class UnknownHookError(SpecError):
    def __init__(self, line, column, hook, known_hooks):
        super().__init__(
            line=line,
            column=column,
            message=f"unknown hook '{hook}' — must be one of: {', '.join(known_hooks)}",
        )
