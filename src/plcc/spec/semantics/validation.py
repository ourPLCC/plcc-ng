import re

from .CodeFragment import CodeFragment
from .InvalidClassNameError import InvalidClassNameError
from .SemanticSpec import SemanticSpec
from .UndefinedBlockError import UndefinedBlockError
from .UndefinedTargetLocatorError import UndefinedTargetLocatorError
from .UnknownHookError import UnknownHookError

KNOWN_HOOKS = ('top', 'import', 'class', 'init', 'body', 'file')


def validate_semantic_spec(semanticSpec: SemanticSpec):
    return SemanticValidator(semanticSpec).validate()

class SemanticValidator:
    def __init__(self, semanticSpec: SemanticSpec):
        self.semanticSpec = semanticSpec
        self.errorList = []

    def validate(self) -> list:
        if (self._isCodeFragmentListEmpty()):
            return self.errorList

        for codeFragment in self.semanticSpec.codeFragmentList:
            self._checkForErrors(codeFragment)
        return self.errorList

    def _checkForErrors(self, codeFragment):
        if self._isTargetLocatorUndefined(codeFragment):
            self._appendUndefinedTargetLocatorError(codeFragment)
        else:
            self._checkTargetLocatorClassName(codeFragment)
            self._checkTargetLocatorHook(codeFragment)
        self._checkUndefinedBlock(codeFragment)

    def _checkTargetLocatorClassName(self, codeFragment: CodeFragment):
        if not re.match(r'^[A-Z][A-Za-z0-9_]*$', codeFragment.targetLocator.className):
            self.errorList.append(InvalidClassNameError(codeFragment.targetLocator.line))

    def _checkTargetLocatorHook(self, codeFragment: CodeFragment):
        locator = codeFragment.targetLocator
        if locator.modifier is not None and locator.modifier not in KNOWN_HOOKS:
            column = len(locator.className) + 2
            self.errorList.append(
                UnknownHookError(locator.line, column, locator.modifier, KNOWN_HOOKS))

    def _checkUndefinedBlock(self, codeFragment: CodeFragment):
        if codeFragment.block == None:
            self.errorList.append(UndefinedBlockError(codeFragment.targetLocator.line))

    def _appendUndefinedTargetLocatorError(self, codeFragment):
        self.errorList.append(UndefinedTargetLocatorError(codeFragment.block.lines[0]))

    def _isCodeFragmentListEmpty(self):
        return True if len(self.semanticSpec.codeFragmentList) == 0 else False

    def _isTargetLocatorUndefined(self, codeFragment: CodeFragment):
        return True if codeFragment.targetLocator == None else False
