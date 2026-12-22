# plcc-rep runtime errors

## Problem

A generated interpreter sorts everything that can go wrong while it handles
one input into two kinds of record:

| what happened | record kind | interpreter | plcc-rep |
| --- | --- | --- | --- |
| the entry point raised a `LanguageError` | `error` | continues | prints the message, continues |
| anything else | `specification_error` | exits 1 | prints `Specification error: …` and `Fix the errors in your specification and re-run.`, exits 1 |

"Anything else" covers two different situations:

- **The specification is broken.** The interpreter cannot load the input
  tree, or the entry point returns something that is not a string.
- **The input program failed at run time.** The entry point raised an
  exception the language author did not turn into a `LanguageError`: a
  primitive given a bad argument (`chr(-5)` in Python), or recursion deeper
  than the target runtime's call stack allows (`RecursionError`,
  `StackOverflowError`, `RangeError: Maximum call stack size exceeded`).

The second situation is common, because a language built on plcc-ng is
mostly primitives written in the target language, and each one can raise a
native exception. Treating it as the first does two kinds of harm:

- A session that should survive one bad input ends, and the rest of the
  input is never evaluated.
- The user is told to fix a specification that may be fine.

The runtime cannot tell whether such an exception is the program's fault
(it passed a bad argument) or the specification's (a primitive did not check
its argument). So the honest report names what happened, an error while the
program ran, and blames no one.

Stack-depth limits make the problem worse, because they differ by target. On
one measured language, direct recursion failed past about 330 levels on
Python and 2,800 on Java and JavaScript, so one program can run on two
targets and be called a specification error on the third.

## Goals

- An exception other than `LanguageError` raised while the entry point runs
  is reported as a runtime error. The session continues.
- Specification errors are reported as specification errors only when the
  interpreter could not load the input tree or the entry point returned
  something other than a string.
- Stack exhaustion is a runtime error like any other.
- No error label ends with a dangling colon separator when the exception has
  no message.

## Non-goals

- Raising Python's recursion limit to bring the three targets' ceilings
  closer together. Raising it without also enlarging the thread's stack can
  crash CPython outright, so it is a separate change with its own risk.
- Giving low-level commands, `plcc-lang-run` among them, a standalone mode
  that prints errors as text on stderr and exits nonzero. This design keeps
  out of that change's way (see Constraints) but does not make it.
- Changing what `plcc-rep` does with `error` or `specification_error`
  records, beyond the dangling separator.
- Changing `plcc-rep`'s exit status for a session in which some input failed.

## Anti-goals

- `plcc-rep` must not need to know any target's exception names. Third-party
  language extensions emit their own exception types, and `plcc-rep` treats
  every target's records the same way.
- No input program, however it fails while running, may end the session or
  produce the advice to fix the specification.

## Constraints

- **Extensions that do not change keep working.** A language extension that
  never emits the new record kind still emits `specification_error` for
  these failures, and `plcc-rep` handles it as it does today. Adding the
  record kind is therefore backward compatible, and the change is a fix.
- **User-facing errors go to stdout.** Errors about the user's language or
  input are printed on stdout, so students who redirect stdout still see
  them (`2026-05-28-039-level-2-errors-to-stdout-design.md`). A runtime
  error is one of these.
- **The interpreter decides only what it must.** It ends the session only
  when it cannot go on, which is when the specification is broken. Whether a
  runtime error should end anything is the caller's decision, and
  `plcc-rep`'s is to continue.
- **Record text is computed in one place, apart from exit decisions.** The
  text `plcc-rep` prints for each interpreter record comes from one function
  that neither prints nor exits, and that code outside `plcc.cmd` can import.
  A later standalone mode for `plcc-lang-run` can then print exactly what
  `plcc-rep` prints for the same record.

## Approaches

1. **A new record kind, `runtime_error`** (chosen). The interpreter emits it
   for an exception raised while the entry point runs, and keeps reading
   input. `plcc-rep` prints it with its own label and continues. It is
   explicit and additive, and it leaves `specification_error` meaning what
   its name says.
2. **Reuse `error`**, the record kind `LanguageError` uses. It needs no
   protocol change, but `plcc-rep` prints only an `error`'s message, so the
   user would see `chr() arg not in range(0x110000)` with no exception type
   and no sign that something unexpected happened. It would also erase the
   difference between a language rejecting input on purpose and a language
   failing, which anyone reading `--verbose-format=json` output needs.
3. **Keep `specification_error` and add a `phase` field** (`load` or `run`).
   It adds no record kind, but the kind's name would keep claiming the
   specification is at fault for records where it may not be, and every
   consumer would have to know to look at the field.

A separate record kind for stack exhaustion was considered and rejected.
Recognizing it means `plcc-rep` or each interpreter matching
target-specific exception names, and the native messages already say what
happened: Python's is `maximum recursion depth exceeded` and JavaScript's
`Maximum call stack size exceeded`, and Java's exception type,
`StackOverflowError`, says it by itself.

## Design

### The protocol

A new record kind, emitted by the interpreter on stdout:

```json
{"kind": "runtime_error", "type": "<exception type>", "message": "<message>"}
```

`type` and `message` mean what they mean in `error` and
`specification_error`. `message` is `""` when the exception has none.

Each interpreter handles one input in three steps, and the step that fails
decides the record:

| step | what fails | record | interpreter |
| --- | --- | --- | --- |
| 1. load | the input line cannot be deserialized into a tree | `specification_error` | exits 1 (unchanged, except new on Haskell) |
| 2. run | the entry point raises a `LanguageError` | `error` | continues (unchanged) |
| 2. run | the entry point raises anything else, stack exhaustion included | `runtime_error` | continues |
| 3. check | the entry point returned something other than a string | `specification_error` | exits 1 (unchanged) |

Today each interpreter wraps all three steps in one handler, so the change
in each is to give step 2 its own handler.

### The four interpreters

- **Python** (`main.py.jinja`): step 2's handler catches `Exception`, which
  includes `RecursionError`.
- **Java** (`Main.java.jinja`): a failure inside the entry point arrives as
  an `InvocationTargetException`. A cause that is not a `LanguageError`
  becomes a `runtime_error`. This includes `StackOverflowError`, which is an
  `Error`, not an `Exception`, and which reflection wraps all the same.
  Deserialization failures, a failed method lookup, and a `null` result stay
  `specification_error`.
- **JavaScript** (`main.js.jinja`): any non-`LanguageError` thrown by the
  entry point becomes a `runtime_error`, `RangeError` included.
- **Haskell** (`emit.py`): an exception caught while evaluating the entry
  point becomes a `runtime_error`; a JSON decoding failure stays
  `specification_error`, and now also ends the interpreter with status 1,
  as on the other targets (it used to continue). Two existing defects in
  this path get fixed because the goals depend on them:
  - `evaluate` forces the result only to its outermost constructor, so an
    exception deeper inside the returned string escapes the handler, is
    thrown while the record is encoded, and kills the interpreter. Step 2
    must force the whole string inside the handler.
  - `type` and `message` are both `show e`. `type` should be the type of
    the exception inside the `SomeException` and `message` its text, so
    `plcc-rep` does not print the same text twice.

### plcc-rep

- A `runtime_error` prints, on stdout, `Runtime error: <type>: <message>`,
  and `plcc-rep` continues with the next input.
- For `runtime_error` and `specification_error` both, a label whose message
  is empty omits the separator (`Runtime error: StackOverflowError`), and a
  label whose type is empty omits the type (as `specification_error` already
  does).
- `specification_error` is otherwise unchanged: its label, the advice line,
  and the exit with status 1.
- `--verbose-format=json` prints the record as-is, as it does for every
  record kind.

The function that turns a record into the text above follows the
constraint on record text: it returns the text and does not print, exit,
or decide whether the session continues.

With the reproductions from the problem reports:

```text
$ printf '1\n-5\n2\n' | plcc-rep -s spec.plcc
1
Runtime error: ValueError: chr() arg not in range(0x110000)
2
$ echo $?
0
```

```text
$ printf '1\n100000\n2\n' | plcc-rep -s spec.plcc
1
Runtime error: RecursionError: maximum recursion depth exceeded
2
$ echo $?
0
```

### Documentation

Every page that says a non-`LanguageError` exception is a specification
error, or that lists the record kinds, changes to match:

- `docs/cli/commands/plcc-rep.md`, "Startup and errors": add runtime errors
  as a third category, and narrow specification errors to load failures and
  a wrong return type.
- `docs/language-guide/semantic.md`: the paragraph after the `LanguageError`
  paragraph.
- `docs/language-guide/languages/{python,java,javascript,haskell}.md`: the
  sentence after each `LanguageError` example. Each page may note the
  target's stack-exhaustion exception.
- `docs/cli/guide/language-extensions.md`, "The `_run()` protocol": add
  `runtime_error`, and say that an extension that does not emit it still
  works but ends the session on such failures.

`docs/migration.md` describes the move to 2.0 and stays as it is.

### Release notes

The release notes call out one visible change: an input that raises an
exception other than a `LanguageError` used to make `plcc-rep` exit with
status 1, and now the session continues and `plcc-rep` exits 0. A script
that detected such failures by the exit status will no longer see them.

## Supersedes

`2026-06-27-rep-error-taxonomy-design.md`, in part: its "Specification
Error" category no longer includes "logic bugs in the semantics
implementation that surface at runtime (… any uncaught exception that is
not a deliberate `LanguageError`)", and its table's `specification_error`
row is narrowed the same way. Those exceptions are now runtime errors, and
the session continues. The rest of that spec stands.

`2026-06-30-127-rep-protocol-language-error-design.md`, in part: where its
documentation says any exception other than a `LanguageError` is a
specification error that ends the session, that text is replaced as
described under Documentation above.

## Left to the builder

- Where the record-text function lives and what it is called, within the
  constraint above.
- How Haskell forces the whole result string and names the exception type,
  provided neither needs a new package dependency.
- Which test tier covers each behavior. At least one test per target shows
  a native exception becoming a `runtime_error` with the interpreter still
  reading input, and at least one `plcc-rep` test reproduces the session
  above: earlier output, the runtime error, later output, exit status 0.
- Whether to test stack exhaustion on every target or only where it is
  cheap. Java and JavaScript reach it within a few thousand levels and
  Python within a few hundred; Haskell's default stack is large enough that
  a test may not be practical.
