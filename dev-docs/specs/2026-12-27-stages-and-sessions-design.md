# Stages and sessions

An architecture for the parts of plcc-ng that process a user's program:
scanning, parsing, and running. Building a specification (`plcc-make` and the
commands under it) is not changed.

## Working notes

*Remove this section before merging.*

**Settled**

- Stages are shared code; pipe commands and interactive commands are separate
  front ends (see Approaches).
- The three rules under "What may change".
- Semantics may print, except in Haskell. `_run()` still returns a string in
  every language, and an empty string prints nothing.
- Pipe commands stop at the first error with a nonzero exit, which makes them
  the tools for grading.
- Every command writes results to stdout and errors to stderr, including errors
  in the user's input. No option changes that; the documentation shows how to
  redirect both to one file.
- Interactive commands carry on after an error, wherever the input comes from,
  and exit 1 at the end if a file or pipe had one (see "Errors in the
  interactive commands").
- Interactive commands have no JSON output. `plcc-tokens` and `plcc-trees` write
  only JSON, and `plcc-lang-run` writes plain text.
- `plcc-lang-run --trees=FILE` reads trees from a file, so that the program can
  read stdin.
- A program fails if an exception escapes `_run()`. A session continues for as
  long as the interpreter is running. An escaped exception shows a full
  traceback, except `LanguageError`, which shows only its message.
- Line numbers count through a whole session, and a scanning or parsing error
  shows the offending line (see "Error positions").
- `plcc-tokens` writes each source line once, as its own record, so that
  `plcc-trees` can show it in an error.
- A successful stream of trees ends with a marker, so that any failure reaches
  the end of a pipeline.
- Steps 3 to 5 are released together as 3.0.0, by the end of April 2027.
- Named pipes carry the session channel.

**Open**

- Nothing. The design waits for approval.

## Purpose

PLCC helps people learn how languages are processed by letting them build a
language, use it, and look inside each step. When production concerns conflict
with clarity, clarity wins.

That asks for two things at once:

- **Pipe commands.** Someone can run, inspect, test, or grade one stage, and
  can join stages by hand: scan, then parse, then interpret.
- **Interactive commands.** Someone can use `plcc-scan`, `plcc-parse`, and
  `plcc-rep` without knowing that stages, records, or protocols exist.

## Problem

One model, the JSON filter, serves both today. It suits a stage that turns one
input into one output and stops. It does not suit a session, which outlives
errors, reads input a line at a time, and hosts a running program. The
mismatch shows up as special cases:

- **Errors.** A session must continue after an error, so `plcc-tokens` and
  `plcc-trees` write errors to stdout as records and exit 0. Run by hand, a
  stage that failed looks as if it succeeded.
- **Incomplete input.** After each line, `plcc-rep` and `plcc-parse` start the
  scanner and parser again on the whole buffer. The parser marks trees that
  could still grow with `hold` records, and the caller discards or replays the
  rest.
- **The running program.** Its stdin carries trees and its stdout carries
  records. A `print` in the semantics mixes with the records, a deliberate exit
  is reported as a crash, and the program cannot read input at all.

## Goals

- Each pipe command behaves as a normal command-line tool: data on stdout,
  errors on stderr, nonzero exit on failure.
- Semantics code can print and exit in the ordinary way for its language.
- Errors and incomplete input are ordinary values inside the interactive
  commands, not records to be recognized in a stream.
- A stage is defined by the data it takes and gives, not by how it is run, so
  that a stage could later be generated, replaced, or run as a service.

## Non-goals

- Generating scanners or parsers in the target language, or producing a single
  executable from a specification.
- Running the scanner or parser as services, or letting `plcc-rep` select a
  different scanner or parser.
- Changing how a specification is built, or the diagram commands.
- Letting Haskell semantics print. `_run` is pure there and stays so.

## What may change

Three rules decide what this work may change:

1. **Specifications that work today keep working.** Breaking one needs an
   exceptional reason and a migration note.
2. **Commands, options, output, and exit statuses may change** when that makes
   them clearer for people or for scripts. Each change is given in this document
   with its reason, and the documentation and course materials are updated to
   match.
3. **A decision the old architecture forced is reconsidered, not automatically
   reversed.** Some are still right.

Only interfaces this architecture touches are considered. Error handling, and
how a session behaves when a stage reports an error, come first: they are where
the old architecture forced the most compromises.

**Timing.** A course is written around plcc-ng: a textbook, lessons,
assignments, and exams. It next runs in Fall 2027. Changes that affect its
instructions or expected output must be released early enough to update it.

These are the changes outside error handling, which has its own section:

| Situation in `plcc-rep` | Today | After |
| --- | --- | --- |
| Semantics print `7` with no newline, then return `nil` | `7` and `nil` on separate lines | `7nil` |
| `_run()` returns an empty string | a blank line | nothing |
| Semantics read standard input | not possible | possible when stdin is not the program source |

`plcc-scan`, `plcc-parse`, and `plcc-rep` lose the `--verbose-format` option, and
with it `plcc-rep`'s results as JSON. They keep `-v`, which always writes text to
stderr. A script that wants data uses the pipe commands, whose records are
always JSON. Other commands keep the option: it formats their `-v` events, and
commands that run other commands use it to collect them.

The events shown by `-v` describe how the commands work inside. They may change
with it.

**An anti-goal:** no beginner should meet a protocol, a mode flag, or a JSON
record in order to use an interactive command.

## Architecture

```text
   plcc-tokens   plcc-trees            plcc-scan  plcc-parse  plcc-rep
        |             |                      |        |           |
        |       parser plugin                |        |           |
        |             |                      |        |           |
        +-------------+----------+-----------+--------+-----------+
                                 |                                |
                       scanning and parsing               session protocol
                          (Python code)                           |
                                                             interpreter
                                                       (generated program)
```

Three parts:

1. **Stage code.** Scanning and parsing are Python code that neither prints,
   exits, nor starts processes.
2. **Front ends.** Pipe commands and interactive commands are separate, thin
   users of that code. Each decides for itself how to show an outcome and
   whether to go on.
3. **The interpreter.** It is written in the target language, so it must be
   another process. It is the only place a session needs a protocol.

## Stage code

**Scanning** takes the lexical rules and source lines, and yields tokens, skips,
and lexical errors in order. `plcc.scan.scanner.Scanner` already does this.

**Parsing** takes the LL(1) analysis and tokens, and yields one outcome for each
program in the input:

| Outcome | Meaning | Carries |
| --- | --- | --- |
| tree | a complete program | the tree, and whether more input could extend it |
| incomplete | a valid start that ran out of input | where it starts, and the error to show if no more is coming |
| error | a lexical or syntax error | message, stage, location, and the text of the line |

`plcc.parser.predictive_parser.parse` parses one program. The logic around it,
for several programs, empty input, and a grammar that matches nothing, is in
`plcc-parser-table`'s `main` and moves into the stage code.

An error in the user's input is an outcome, because it is an expected result of
scanning or parsing. Exceptions are for failures of the tool, such as an
unreadable analysis file.

The caller says which line number the input starts at, so that a session can
number its lines continuously.

**Parsing treats a lexical error as the end of what it can trust.** It yields the
programs that were complete before the error, then the error. If the last of them
could have been extended by more input, it is not yielded, because the error may
be in the middle of it. In a language with `+`, `1 @ + 2` runs nothing. A
misplaced token there already has that effect.

The interactive commands call this code directly. They still scan and parse the
whole buffer after each line, which keeps the current behavior of evaluating
complete programs and holding the rest. The `hold` record and the
`--hold-markers` option are removed.

## Pipe commands

```bash
plcc-tokens plcc-ng/spec.json prog \
  | plcc-trees --ll1=plcc-ng/ll1.json \
  | plcc-lang-run --target=Python --output=plcc-ng/Python
```

The commands take the arguments they take today, and `plcc-lang-run` gains
`--trees=FILE`.

- **`plcc-tokens`** writes token records, and a line record before the tokens of
  each line. At the first lexical error it writes the error to stderr and exits
  1.
- **`plcc-trees`**, and any parser plugin, writes each tree as it is completed.
  At the first error, including incomplete input, it writes the error to stderr
  and exits 1.
- **`plcc-lang-run`** runs each tree and writes plain text to stdout: whatever
  the program prints, then each result on a line of its own, or nothing if the
  result is an empty string. At the first error it writes the message to stderr
  and exits 1. If the semantics exit by themselves, it exits with their status.

**`plcc-tokens` and `plcc-trees` write only JSON,** one record to a line, with no
option for another format and no change of format on a terminal. Stages then join
with no options, and what someone sees on screen is what the next stage
receives. `plcc-scan` and `plcc-parse` are the readable versions.

**`--trees=FILE` lets the program read input.** By default the generated program
reads every tree from stdin before it runs the first, so semantics that read
input see end of file rather than a tree. Given a file, it reads the trees from
there and leaves stdin to the semantics:

```bash
plcc-lang-run --target=Python --output=plcc-ng/Python --trees=trees.json < input.txt
```

A grading script can build the trees once and run them against several inputs.
`plcc-lang-run` passes the option to `plcc-<lang>-run`, which passes it to the
generated program. Only an ordinary file is promised to work, not a shell's
`<(...)`.

**Line records** carry the source text once, so that tokens stay small and
`plcc-trees` can show the offending line without opening the source, which may
have been piped in or edited since:

```json
{"kind": "line", "file": "prog", "line": 2, "text": "add1(x, @)"}
```

A line without tokens has no record. Parser plugins receive these records.

**A failure reaches the end of the pipeline.** A successful stream says that it
is complete, and a stage that does not see this exits 1:

- `plcc-tokens` ends with its `eof` token, as it does today, and omits it after
  an error.
- `plcc-trees`, and any parser plugin, ends with `{"kind": "end"}`, and omits it
  after an error.

A stage whose input is cut off first does what it can. `plcc-trees` writes the
trees that were complete, but not a last one that more input could have extended.
`plcc-lang-run` runs the trees it received. Then each reports on stderr, in one
line, that its input ended early, and exits 1. This also catches an incomplete
file given to `--trees`.

A shell reports only the last command's status unless `pipefail` is set. With
these markers the last command's status is enough, in any shell. The exception is
a program whose semantics exit by themselves: its own status is the last one,
even if an earlier stage failed.

`--trace` still adds trace records to stdout, and is the only thing that does.
Today `plcc-trees` also writes them, without being asked, for a program with a
syntax error, and the interpreter mistakes them for trees. Tool failures, such as
a missing file, go to stderr with a nonzero exit, as they do today.

## Errors in the interactive commands

These commands are for exploring, so they show everything that happened and
carry on where they can. Bold marks a change from today.

| Error | Today | After |
| --- | --- | --- |
| Unrecognized character, `plcc-scan` | shown; carries on | same |
| Unrecognized character, `plcc-parse` and `plcc-rep` | drops the rest of the file or typed input, and the results before it | drops the rest, **keeps the results before it** |
| Syntax error | keeps the results before it, drops the rest of the file or typed input | same |
| `LanguageError` escapes `_run()` | its message; runs the next program | same |
| Any other exception escapes `_run()` | `Runtime error:`, its type, and its message; runs the next program | **a full traceback**; runs the next program |
| `_run()` returns something other than a string | `Specification error:` and a message; ends the command | a message; **runs the next program** |
| The interpreter cannot start | `Specification error:` and a traceback; ends the command | same |
| Semantics exit with status 0 | ends with "interpreter exited unexpectedly" | **ends quietly** |
| Semantics exit with another status | the same message | **ends with a message naming the status** |
| A source file does not exist | a Python traceback | **ends with a plain message** |

After dropping the rest of a file, a command goes on to the next file; after
dropping the rest of typed input, it returns to the prompt.

| Situation | Exit status today | After |
| --- | --- | --- |
| An error in a file or pipe, and the command carried on | `plcc-scan` 0, `plcc-parse` 1, `plcc-rep` 0 | **1**, at the end |
| An error typed at the prompt, and the command carried on | `plcc-scan` 0, `plcc-parse` 1, `plcc-rep` 0 | **0** |
| The interpreter cannot start, or a source file is missing | 1 | 1 |
| Semantics exit by themselves | 1 | **the status they chose** |

### When the semantics fail

**A program fails if an exception escapes `_run()`,** or if `_run()` returns
something other than a string. `plcc-rep` runs the next program, and a pipeline
stops with status 1.

**A session continues for as long as the interpreter is running.** It ends early
only if the semantics exit, or the interpreter crashes or never starts. Nobody
classifies errors by how serious they are: semantics that can go on raise, and
semantics that cannot go on exit.

**The message suits its reader:**

- **`LanguageError`** shows only its message, such as `no binding for x`. It is
  for a mistake in the user's program, where a traceback through the interpreter
  would not help. It has no other effect.
- **Any other exception** shows what the target language normally shows, including
  where it happened. It is usually a mistake in the semantics. The paths are
  those of the generated files, as they already are for errors at startup.

Deprecating `LanguageError` was considered, since it no longer decides whether a
session continues. It was kept because nothing else shows a clean message and
still counts as a failure.

Today these are three kinds of record, `error`, `runtime_error`, and
`specification_error`. The names mix who is at fault with whether the session
goes on, and the interpreter cannot always know who is at fault. They are
removed.

### Why they carry on

**Stopping at the first error in a file or pipe was considered,** since it would
match the pipe commands. It was rejected because people use these commands to
see several errors in one run: a first scanner that recognizes only part of its
input, or a file of examples in which some lines are meant to fail. Someone who
wants to stop at the first error uses the pipe commands.

### Streams

All of these errors go to stderr. Today, errors in the user's input, and most
errors from the semantics, go to stdout. Using stderr is the Unix convention, and
students should learn one that holds for the next command they meet.

The errors went to stdout so that students who redirect output would still find
them in the file. `> out.txt 2>&1` does that, and the documentation shows it.
There is no option for it: redirection is the lesson that carries over to other
commands.

So that results and errors keep their order when both go to one place, a command
flushes stdout before it writes an error. The partial tree that `plcc-parse`
shows before a syntax error is output, and stays on stdout.

### Error positions

**Standard input is one source, so its lines are numbered once.** Today each
input typed at the prompt starts again at line 1. Instead, the count continues
through the session, and includes lines that were dropped after an error. Piped
input is already numbered this way. Each file still starts at line 1. The same
numbers appear in the tokens and trees that `plcc-scan` and `plcc-parse` print.

**A scanning or parsing error shows the line it is on,** with a caret under the
column:

```text
-:2:9: error: unrecognized character '@'
    add1(x, @)
            ^
```

In a session, the number cannot match the line in a file the user pasted from.
The text of the line can be searched for. Lines the semantics read as input are
not counted.

The pipe commands show errors the same way; `plcc-trees` takes the line from the
line records. Errors from the semantics give no position in the user's program,
and that does not change.

## The interpreter

### Two modes

By default a generated interpreter is a pipe command, as described above. Given
`--session=ADDRESS`, it is one end of a session. `plcc-lang-run` passes the
option to `plcc-<lang>-run`, which passes it to the generated program. The
option is for other tools, and only the extension guide and command reference
describe it.

### The channel

In a session, the protocol has a channel of its own:

```text
plcc-rep  <-- trees and results ------->  interpreter
terminal  <-- stdin, stdout, stderr --->  interpreter
```

The channel is an ordered, two-way stream of UTF-8 lines, each one JSON object.
Unknown fields are ignored, so that fields can be added later.

From `plcc-rep`:

```json
{"kind": "run", "tree": {"kind": "tree"}}
```

From the interpreter:

| Record | When |
| --- | --- |
| `{"kind": "ready", "protocol": 1}` | once, after the generated classes load |
| `{"kind": "result", "value": "..."}` | `_run()` returned a string |
| `{"kind": "failed"}` | the program failed, and the interpreter has written why to stderr |

The interpreter answers each `run` with exactly one `result` or `failed`, and
`plcc-rep` waits for the answer before it sends the next `run`. The interpreter
writes its own error messages, as an ordinary program does, so they are the same
in a session and in a pipeline.

### What `_run()` returns

`_run()` returns a string in every language, and may also print. An empty string
prints nothing, so semantics that print everything themselves end with
`return ""`. Returning anything else fails the program, which catches a forgotten
`return`.

`void` was considered, since it suits semantics that only print. It was rejected
because it breaks every existing Java specification, Haskell's pure `_run` can
produce output only by returning it, and a returned answer is easier to test.

### Printed output

The program's stdout and stderr are `plcc-rep`'s own, so text appears as the
program prints it, partial lines included. To keep the order right:

- the interpreter flushes stdout before it writes an error, and makes sure
  everything printed has been written before it sends its answer;
- `plcc-rep` flushes its own output before it sends a `run`.

Printed text that precedes an error stays visible.

### Input

The interpreter inherits `plcc-rep`'s stdin. A program can read from the terminal
in an interactive session, or from piped input when the source comes from files.
When the source itself is piped into `plcc-rep`, that input has been used up and
the program sees end of file.

### Ending

- **`plcc-rep` is done.** It closes the channel, and the interpreter exits 0.
- **The program exits by itself.** The channel closes before an answer arrives.
  `plcc-rep` runs nothing further. If the status is 0, it exits 0 and says
  nothing. If the status is another number, it reports on stderr that the
  interpreter exited with that status, and exits with it.
- **Exiting is the extension's job to support,** because languages differ:
  Python and Haskell raise an exception, while Java and Node stop at once. When
  the semantics exit in their language's ordinary way, the interpreter ends with
  that status, and text already printed still appears.
- **^C.** `plcc-rep` exits 130, as it does today.
- **The interpreter ends before it is ready.** `plcc-rep` says that the
  specification has an error, as it does today, and exits 1. If the
  cause is an extension that does not accept `--session`, the message says that the extension needs updating.

`plcc-rep` must never wait forever on an interpreter that has ended, including
one that ends before it opens the channel.

### What carries the channel

**Two named pipes, one for each direction.** `plcc-rep` creates them, and the
program opens each by its path, like a file. `ADDRESS` holds the two paths.

A throwaway test compared named pipes with a socket on the local machine, using
a small program in each language:

| System | Named pipes | Local socket |
| --- | --- | --- |
| Linux | pass in all four languages | pass in all four languages |
| macOS (Intel) | pass in Python, Java, and JavaScript; Haskell not run | the same |
| Windows 11 | pass in all four languages, with two-way pipes | pass in Python, Java, and JavaScript; Haskell passes after two fixes |

It covered a one-megabyte message, text that is not ASCII, the order of printed
text and answers, reading stdin, a program that exits or never connects,
`plcc-rep` being killed, and ^C. It started each program directly, not through
`plcc-lang-run`.

Both can work everywhere, so named pipes are chosen because they add no
dependency and do not use the network. Sockets would need Haskell's `network`
package, which did not build on the Windows machine until `sh` was on the `PATH`.
They would also need a secret, because any local user can connect to a local
port. Passing an extra file descriptor was ruled out earlier: Python cannot do it
on Windows, and Java has no standard way to open a descriptor by number.

What the test showed about using them:

- **On Linux and macOS,** `plcc-rep` holds both ends of the pipe it writes to
  until the program is ready. Otherwise opening it can block, or the program can
  see a false end of input. It then lets go of the reading end, so that writing
  to a program that has ended fails instead of waiting.
- **On Windows,** `plcc-rep` creates both pipes as two-way, although each carries
  one direction. Haskell asks for read access even when it opens a file only to
  write, and a one-way pipe refuses it. The pipes reject remote connections.
- **Waiting for the program to connect** must also watch for the program ending.
- **JavaScript** sends its answer only after Node reports that printed text has
  been written.

## Keeping services within reach

A stage has a defined input and a defined set of outcomes, whatever runs it. If
replaceable scanners or parsers are wanted later, a service can stand behind the
same interface as the stage code, and the session protocol is the pattern to
extend. Nothing else is built for that now: no request numbers, no capability
negotiation, and no options that select a service.

## Approaches

- **Shared stage code with two kinds of front end** (chosen). Each front end
  gets the behavior that suits it, and most of the protocol disappears. The cost
  is that `plcc-rep` is no longer literally the pipeline, so tests must show
  that the two routes agree.
- **Mode options on every command.** Pipe commands would behave normally by
  default and speak records when a parent asks. This fixes use by hand, but
  moves the special cases behind an option rather than removing them.
- **Every stage as a long-lived service.** One message protocol would cover
  scanning, parsing, and running, and any stage could be in any language. It
  would need the most machinery, and every stage would still need a second mode
  to work in a pipe. Nothing planned needs it now.

For the interpreter, two ways of handling printed output were considered:

- **A separate channel for the protocol** (chosen). Printing, exiting, and
  reading input work without the runtimes imitating them.
- **Replacing the target language's print functions,** so that each write
  becomes a record. This needs no new channel, but each runtime must intercept
  every way of writing, and input remains impossible.

## Order of work

Each step leaves the interactive commands working.

1. **Safety net.** Collect sessions from the textbook, the course's assignments
   and demos, the documentation fixtures, and the `languages-ng` tests. Record
   what they print now.
2. **Channel test.** Done; see "What carries the channel".
3. **Interpreter sessions.** Add `--session` to `plcc-lang-run` and the four
   language extensions, and move `plcc-rep` to it. This brings printing, input,
   deliberate exits, and the empty string. Remove `--verbose-format` from the
   interactive commands. The interpreter's default mode does not change yet.
4. **Stage code.** Move the parsing logic out of `plcc-parser-table`, and have
   `plcc-scan`, `plcc-parse`, and `plcc-rep` call the stage code. This brings the
   rest of the interactive error handling: streams, exit statuses, and positions.
5. **Pipe command defaults.** Change how `plcc-tokens`, `plcc-trees`,
   `plcc-parser-table`, and `plcc-lang-run` report errors, and make
   `plcc-lang-run` print plain text and accept `--trees`. Add the line records and
   the end marker.

Steps 3, 4, and 5 are breaking changes. Step 3 breaks third-party language
extensions, which must accept `--session`; there is no fallback to the old
protocol. Step 4 breaks scripts that read errors from the interactive commands'
stdout or rely on their exit status. Step 5 breaks scripts that read errors or
results as records from the pipe commands, and third-party parser plugins, which
must accept line records and write the end marker.

### Releases

**Steps 3 to 5 are released together as 3.0.0,** so that course materials and
extensions are updated once rather than three times. The target is the end of
April 2027, which leaves time to update the course before Fall 2027.

- Step 1 merges to `main` as usual, since it changes nothing for users.
- Merging to `main` releases, so steps 3 to 5 collect on a shared branch named
  `3.0`, with one pull request for each step. Fixes to 2.x still go to `main`
  and are merged into `3.0`.
- `CONTRIBUTING.md` says there is no shared integration branch. It records this
  exception and its reason while the branch exists.
- The CI and documentation test workflows run only on pull requests into `main`.
  They must also run on pull requests into `3.0`.
- Before the release, `plcc-rep` is tried on native Windows and macOS with each
  language: printing, reading input, and ^C.

## Testing

- **Only intended changes.** The recorded sessions from step 1 pass after every
  step, apart from the differences listed in this document.
- **The two routes agree.** For a set of specifications and inputs, the pipeline
  and `plcc-rep` give the same results, and the same message, position,
  and line for the first error.
- **Every runtime** is tested for each answer. Python, Java, and JavaScript are
  also tested for a partial line, output followed by an error, exits with status
  0 and another status, and reading input.
- **Interactive errors.** Each row of the error and exit status tables is tested,
  from a file and at the prompt, including which stream the error goes to.
- **No hangs.** Tests that start an interpreter run under a timeout, including
  one whose interpreter ends before it opens the channel.
- **Input in a pipeline.** Every runtime whose semantics can read input is tested
  with `--trees=FILE`, and without it, where a read gives end of file.
- **Each pipe command** is tested alone for its output, its stderr, and its exit
  status, and for input that is cut off before its end marker. A failure in each
  stage is tested to give the whole pipeline a nonzero status without `pipefail`.

## Documentation

- The language guide says that semantics may print, that printed text comes
  before the result, and that `_run()` still returns a string.
- The command reference, the page on how the commands fit together, and the
  language and parser extension guides describe the new behavior.
- The pages for `plcc-scan`, `plcc-parse`, and `plcc-rep` show how to send
  results and errors to one file with `> out.txt 2>&1`, and note that Windows
  PowerShell 5.1 adds text of its own to the error lines.
- The guides and language pages describe `LanguageError` as the way to show a
  clean message, and no longer mention runtime errors and specification errors as
  kinds.
- The guides and language pages no longer forbid printing from `_run()`.
- `CONTRIBUTING.md`, under "Documentation examples", no longer says that
  `plcc-rep` puts specification errors on stdout.
- The migration guide covers every breaking change.

## Left to the builder

- Names and locations of modules and classes for the stage code.
- How the caret lines up when the line contains tabs, and how a very long line is
  shortened.
- How a very long traceback, such as one from deep recursion, is shortened, and
  whether the runtime's own frames are left out.
- How `-v` events are produced once scanning and parsing are in-process.
- The exact wording of new messages.

## Supersedes

- [2026-04-12-multi-lang-pipeline.md](2026-04-12-multi-lang-pipeline.md), in
  part: section 6, where it has the interactive commands compose scanning and
  parsing from subprocesses; section 8 on interpreter runtime errors; section
  10; and the parts of sections 13.1 and 14 that say what a parser plugin
  accepts and writes, and what a generated interpreter reads and writes. Its
  rule that a failed stage writes to stderr and exits nonzero, which later specs
  set aside, applies again to the pipe commands.
- [2026-05-07-scan-errors-inline-design.md](2026-05-07-scan-errors-inline-design.md),
  in part: `plcc-tokens` no longer writes errors to stdout or exits 0 after one.
  `plcc-scan` still shows every lexical error in place.
- [2026-05-08-scan-verbosity-redesign-design.md](2026-05-08-scan-verbosity-redesign-design.md),
  in part: `plcc-scan` shows lexical errors on stderr, not stdout.
- [2026-05-15-plcc-trees-error-handling-design.md](2026-05-15-plcc-trees-error-handling-design.md),
  in part: `plcc-trees` no longer writes error records to stdout. Several trees
  per input, and the token that ends a stream, stand.
- [2026-05-24-first-error-wins-design.md](2026-05-24-first-error-wins-design.md),
  in part: `plcc-parser-table` no longer receives or passes on lexical errors.
  The interactive commands still show only the first error.
- [2026-05-28-030-parse-trace-design.md](2026-05-28-030-parse-trace-design.md),
  in part: `plcc-parse` shows errors on stderr. Its trees and partial trees stay
  on stdout.
- [2026-05-28-039-level-2-errors-to-stdout-design.md](2026-05-28-039-level-2-errors-to-stdout-design.md),
  entirely: errors in the user's input go to stderr.
- [2026-06-17-093-incremental-parsing-repl-design.md](2026-06-17-093-incremental-parsing-repl-design.md),
  in part: how the parser signals input to hold. The behavior stands.
- [2026-06-27-rep-error-taxonomy-design.md](2026-06-27-rep-error-taxonomy-design.md),
  in part: its kinds of error for anything that happens once a session has
  started, and its records. `LanguageError` stays, and shows only its message.
- [2026-07-23-issues-162-165-run-contract-design.md](2026-07-23-issues-162-165-run-contract-design.md),
  in part: the rule that `_run()` must never write to stdout. The rule that it
  returns a string stands.
- [2026-12-21-rep-runtime-errors-design.md](2026-12-21-rep-runtime-errors-design.md),
  in part: its records, its labels, and that a wrong return type ends the session.
  The rule that an exception does not end a session stands.
- [2026-12-25-rep-partial-stdout-line-design.md](2026-12-25-rep-partial-stdout-line-design.md),
  entirely: printed text no longer shares a stream with records.
