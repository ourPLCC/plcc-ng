# Removing read-only build output

## Problem

On Windows, a rebuild can fail with a traceback when a `plcc-ng` directory
already exists in a OneDrive folder:

```text
PermissionError: [WinError 5] Access is denied: 'plcc-ng\\Python\\runtime\\__pycache__'
```

While it syncs, OneDrive marks directories read-only, and Windows refuses to
remove a read-only directory. `shutil.rmtree` empties the directory, then fails
to remove it. This was reproduced on Windows 11 with plcc-ng 2.0.14:

| Condition | Rebuilds that failed |
|---|---|
| Outside OneDrive | 0 of 5 |
| OneDrive, syncing paused | 0 of 5 |
| OneDrive, rebuilt at once | 6 of 10 |
| OneDrive, rebuilt after syncing finished | 5 of 5 |
| Outside OneDrive, `__pycache__` marked read-only by hand | 2 of 2 |

Retrying for over 30 seconds did not help. Clearing the attribute and retrying
once worked every time. When another process was using the directory, the error
was a different one, WinError 32, and it lasted until that process let go.

Many students are in OneDrive without having chosen it, since new Windows
setups can put Desktop and Documents there. The goal is that their rebuilds
work, and that when old output really cannot be removed, they are told what to
do.

## Design

**One helper.** `remove_tree(path)`, in the new `src/plcc/build/remove.py`,
replaces the four calls to `shutil.rmtree`: `_copy_runtime` in the Python, Java,
and JavaScript emitters, and the change of spec path in `src/plcc/cmd/make.py`.

**Clear and retry.** `remove_tree` passes `shutil.rmtree` an `onexc` handler.
When removing a file or directory raises `PermissionError`, the handler makes
that item writable and tries again, up to five times over about a second.

- It clears the attribute when a removal is refused, not beforehand, because
  OneDrive can set it between a check and the removal. In the experiments it did.
- It adds the owner's write permission to the item's existing mode, so on Linux
  and macOS a directory stays readable. It never changes what a symbolic link
  points to.
- The pauses are for a program that briefly holds an item. The first retry is
  immediate, so the read-only case costs no noticeable time.

**When removal still fails.** `remove_tree` raises an error that carries the
blocked path and the system's reason. The command prints this and exits with
status 1, without a traceback:

```text
plcc-python-emit: error: cannot remove plcc-ng\Python\runtime: <the system's reason>
Close any program that is using it, then try again.
If that does not help, delete the plcc-ng directory.
```

`plcc-make` prints the same message under its own name.

**Partly deleted output is never current.** On a change of spec path,
`plcc-make` deletes the build sentinel before it deletes the directory.
Otherwise, a removal that failed partway could leave a sentinel that vouches for
missing files. The emitters need no change here: `plcc-make` has already deleted
the sentinel by the time it runs them.

**Documentation.** `docs/installation.md` gains a short note for Windows users:
keep projects outside OneDrive if you can, how to tell whether a folder is in
it, and that Desktop and Documents may be.

## Tests

- Unit tests for `remove_tree` simulate a refusal that lasts until the item is
  made writable, so a helper that only retries fails them. Others cover a brief
  refusal, a permanent one, a mode that keeps its other permissions, and a
  symbolic link.
- Unit tests for each emitter and for `plcc-make` cover a rebuild over a refused
  directory, the message when removal fails for good, and stale runtime files
  being gone afterward. For `plcc-make`, they also check that the sentinel is
  gone after a failed removal.
- CI runs only on Linux, so the final check is by hand: on Windows, in a
  OneDrive folder after syncing finishes, rebuild after a spec change with
  Python, Java, and JavaScript, and once after a change of spec path.

## Approaches

- **Clear the attribute when a removal is refused** (chosen). It fixes the
  confirmed cause in one place, and is the pattern Python's own documentation
  shows for read-only files.
- **Only retry.** The experiments rule this out.
- **Overwrite the runtime in place and never remove directories.** This avoids
  the error in the emitters, but needs its own code to find stale files, and
  does not cover `plcc-make` deleting the build directory.
- **Document that OneDrive is unsupported.** Students may not know they are in
  OneDrive, and the error does not mention it.

## Out of scope

- Other effects of OneDrive, such as slow builds or sync conflicts.
- A Windows job in CI.
- The Haskell emitter, which does not delete its output.
