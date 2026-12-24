# Command help text

## Problem

The `--help` text of the `plcc-*` commands has three faults:

- Option descriptions start in different columns, within one command and
  from one command to the next.
- The usage line reads `plcc-scan [-v ...] [options] [SOURCE ...]`. It names
  `-v` first, though a beginner needs `-h` most.
- `plcc-rep` says its files are evaluated "before entering interactive mode".
  Given files, it evaluates them and exits.

## Design

**Usage line.** Every command uses one form: required options, then
`[options]`, then positional arguments.

```text
plcc-scan [options] [SOURCE ...]
plcc-trees --ll1=LL1_JSON [options]
```

**Counting `-v`.** docopt counts a repeated flag only when the usage pattern
repeats it; given `[options]` alone, it rejects `-vv` as a duplicate. Every
command parses through `parse_args` in `src/plcc/cli.py`, so that function
adds `[-v ...]` to the copy of the text docopt parses. Help and error
messages show the command's own text.

**Columns.** Every option description, and every line that continues one,
starts in column 28 (counting from 0), where the shared option text already
puts it. The text is written that way in the source.

**`plcc-rep`.** The `SOURCE` line says that files are evaluated, and that
omitting them, or passing `-`, enters interactive mode, as its page in
`docs/` does.

**Tests.** The checks run over every installed `plcc-*` command, so a new
command or option is covered without being listed. `plcc-version` parses no
options and is exempt. A docs test compares the usage line on each command
page with the command's.

## Approaches

- **Usage line: `[options]`** (chosen) or `[-h] [options]`. The first is
  conventional and shorter, and `[options]` already includes `-h`.
- **Counting: extend the pattern in `parse_args`** (chosen), or collapse
  repeated `-v` flags before docopt sees them. Collapsing means splitting
  bundles such as `-tvv` ourselves.
- **Columns: edit the text** (chosen), or align it when help is printed. A
  formatter is more machinery than fixed text checked by a test.

## Out of scope

Which options commands have, what they do, and the wording of other
descriptions.
