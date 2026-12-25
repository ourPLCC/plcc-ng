# Rejecting unknown hooks and hooks on the wrong class

## Problem

A block whose hook cannot take effect builds anyway, with exit status 0:

- **Unknown hook names.** `Prog:imprt` goes in the body of `Prog`, and
  `Helper:imprt` becomes a separate file, as if neither named a hook.
- **Hooks on a class that cannot take them.** The emitters drop `:init` on an
  abstract class (Java, JavaScript) and any hook on a name that is not in the
  grammar (Java, JavaScript, Python).
- **`:file` on a grammar class.** The guides say it replaces the generated
  file, but the block goes in the class body.

## Design

- **The semantic validator rejects unknown hook names.** The known names are
  `top`, `import`, `class`, `init`, `body`, and `file`. The error shows the
  offending line and lists them:

  ```text
  unknown hook 'imprt' — must be one of: top, import, class, init, body, file
  ```

- **A shared check in `src/plcc/lang/`, `reject_misplaced_hooks`,** sits next
  to `reject_unsupported_hooks`. It reports every offending block on stderr,
  one line each, then exits 1. Each emitter runs it before writing any output.

  | Block | Rejected by |
  | --- | --- |
  | A hook on a name not in the grammar | Java, JavaScript, Python |
  | `:init` on an abstract class | Java, JavaScript |
  | `:file` on a class in the grammar | all four |

  Haskell already rejects a hook on a name that is not a module, with a
  message that lists the valid names, and keeps that check. Python renders
  `:init` on an abstract class, so it still accepts it.
- **The model builder passes `file` through as its own kind,** so the emitters
  can see it on a grammar class.
- **`Helper:body`,** on a name not in the grammar, still produces a separate
  file, as does `Helper:file` and plain `Helper`.
- Specs without these blocks generate the same output as before.
- The language guides say which hooks are errors on which classes.

**Compatibility.** Specs with these blocks build today and will now fail. The
fix is to correct the hook name, drop it, or delete a block that had no effect.
This is a patch release: the blocks were being misplaced or ignored.

**Tests.** Unit tests cover the validator, the model builder, the shared check,
and each emitter. A command test runs `plcc-make` on an unknown hook name.

## Approaches

- **Validator for names, shared emitter check for classes** (chosen). The
  validator has the source line to show; only the emitters know what each
  language can render.
- **Everything in the validator.** It is language-neutral, and Python accepts
  a hook that Java and JavaScript cannot.
- **Reject `:file` everywhere.** The JavaScript guide documents
  `MathHelper:file`, so specs that follow it would break.
- **Make `:file` on a grammar class replace the generated file.** New behavior,
  not a fix.
- **Warn instead of failing.** Warnings are easy to miss, and a new hook name
  must not build on a version that does not know it.

## Out of scope

New hook names.
