# Rejecting code blocks outside the semantic section

## Problem

A `%%%` code block in the lexical or syntactic section, for example because a
`%` divider is missing, is not reported as a mistake:

- **Usually it crashes.** Both section parsers assume every item is a line of
  text, so the author gets a Python traceback ending in
  `AttributeError: 'Block' object has no attribute 'string'`.
- **As the first item of the syntactic section, it is silently dropped.** The
  syntactic parser discards a leading item that is not a line, meaning to
  discard only a divider.

An unclosed block, which can also be misplaced, has an unreadable message: it
prints `{blockLines[0].file}:{blockLines[0].number}` literally instead of
where the block starts.

## Design

- **Each section parser reports a block as an error and carries on,** so the
  section's other errors are still reported, in source order. Both use one
  error class, `MisplacedBlockError`, in `src/plcc/spec/`:

  ```text
  plcc-spec: spec.plcc:4:1: error: code blocks ('%%%') belong in the semantic section — is a '%' divider missing above?
  ```

  It points at the block's opening `%%%`, in the included file if the block
  came from one.
- **The syntactic parser discards a leading item only if it is a divider.**
- **The unclosed-block message gives the file and line where the block
  starts.**
- Specs with code blocks only in the semantic section generate the same output
  as before.

**Compatibility.** A spec whose syntactic section starts with a block builds
today and will now fail. The fix is to move or delete the block, which had no
effect. This is a patch release.

**Tests.** Unit tests cover both parsers, a block from an included file, and
the unclosed-block message. Command tests run `plcc-make` on a block in each
section.

## Approaches

- **Check in each section parser** (chosen). Errors stay in source order, and
  the parsers no longer crash when called directly.
- **One check in `parseSpec`, after it splits the sections.** Slightly less
  code, but block errors would be listed apart from the section's other
  errors, and the parsers would still crash when called directly.
