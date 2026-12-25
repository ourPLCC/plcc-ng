# Rejecting hooks a language does not support

## Problem

JavaScript has no `class` hook, and Haskell has no `class` or `init` hook. The
language guides say so, but a spec that uses one builds anyway: the emitter
drops the block and exits 0, and the author is left to work out why their code
has no effect.

## Design

- A shared check in `src/plcc/lang/`, `reject_unsupported_hooks`, modeled on
  `reject_reserved_field_names`, takes the fragments and the hooks the language
  does not support. JavaScript passes `class`; Haskell passes `class` and
  `init`.
- It reports every offending block on stderr, one line each, then exits 1:

  ```text
  plcc-haskell-emit: error: 'Prog:init': Haskell has no 'init' hook
  ```

- Each emitter runs it before writing any output. In Haskell that is also
  before the check that fragment class names are module names. Otherwise
  `AddOp:init` would be told to use `Op` instead, which fails too.
- A spec that uses none of these hooks generates the same output as before.
- The JavaScript and Haskell guides say that using such a hook is an error.

**Compatibility.** A spec containing one of these ignored blocks builds today
and will now fail. Deleting the block restores the old behavior.

**Tests.** Unit tests cover the shared check, and that each emitter rejects its
unsupported hooks, names the class and the hook, and writes nothing.

## Approaches

- **A shared check called by each emitter** (chosen). Each language states what
  it lacks, and the wording lives in one place.
- **A separate check in each emitter.** Duplicates the logic and the wording.
- **Reject in the model builder.** It is language-neutral, and would have to
  know every target's hooks.
- **Warn instead of failing.** The build would still succeed without the
  author's code.

## Out of scope

Hooks dropped because of the class they target: `init` on an abstract class,
and any hook on a class that is not in the grammar.
