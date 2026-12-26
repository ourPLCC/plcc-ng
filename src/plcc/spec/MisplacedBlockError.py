from .SpecError import SpecError


class MisplacedBlockError(SpecError):
    def __init__(self, line):
        super().__init__(
            line=line,
            column=1,
            message=(
                "code blocks ('%%%') belong in the semantic section — "
                "is a '%' divider missing above?"
            ),
        )
