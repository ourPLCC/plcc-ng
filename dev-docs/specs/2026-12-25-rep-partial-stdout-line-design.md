# Partial stdout lines in plcc-rep

## Problem

A semantic action that writes to stdout without a trailing newline hangs
`plcc-rep`. The generated interpreter sends its records on the same stdout, one
JSON object per line, so the unfinished text joins the record that follows:

```text
7{"kind": "result", "value": "42"}
```

`_read_response` cannot parse that line, prints it as stray text, and waits for
a record that has already gone by. When stdout is a pipe, even the printed line
stays in a buffer, so the user sees nothing at all.

The goal is that someone who forgets a newline sees their text and their
result, and the session continues.

## Design

The change is in `src/plcc/cmd/rep.py`. The runtimes and the protocol stay as
they are.

- **Split the joined line.** Every runtime writes a record as one complete
  line, so stray text can only come before it. When a line is not itself a
  record, `_read_response` looks for a record that runs to the end of the
  line. If there is one, it prints the text before it, then handles the record
  as usual.
- **Only known kinds count:** `result`, `error`, `runtime_error`, and
  `specification_error`. The list lives in `src/plcc/lang/records.py`, beside
  the code that turns those records into text. Any other line is still stray
  text, printed as it is today.
- **Stray text gets a line of its own.** The example above prints `7`, then
  `42`, not `742`. Text that ends in a newline already prints this way, and
  each record under `--verbose-format=json` stays on its own line.
- **The rest follows the record.** An `error` or `runtime_error` continues the
  session; a `specification_error` ends it.

The language guide still tells authors not to write to stdout from `_run`. It
now says that `plcc-rep` puts the stray text on a line of its own, rather than
echoing it "as-is".

**Limitation.** Stray text that itself ends in a complete record of a known kind
is taken for one. A whole line that looks like a record already is.

**Tests.** Unit tests cover stray text before each record kind, stray text that
contains braces or JSON, records whose value contains JSON, the JSON verbose
format, and more than one evaluation in a session. Command tests run real
Python and JavaScript specs under a timeout, so a regression fails rather than
hangs.

## Approaches

- **Split the line in `plcc-rep`** (chosen). It recovers both the text and the
  result, for every target, in one place.
- **Time out when no record arrives.** A timeout cannot tell a hang from a slow
  program, and the result is still lost.
- **Redirect user stdout in each runtime.** This keeps stray text out of the
  record stream altogether, but changes all four targets and overlaps with a
  supported way to print, which is separate work.

## Out of scope

- A supported way for semantic actions to print, including output that joins up
  with what follows it.
- Programs that never return from `_run`.
- Printing while the interpreter loads. `plcc-rep` reports that as unexpected
  startup output and exits; it does not hang.
