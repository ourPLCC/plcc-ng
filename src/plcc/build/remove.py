import os
import shutil
import stat
import sys
import time

from plcc.build import OUTPUT_DIR

# Seconds to wait before each retry. The first is immediate: a read-only item
# can be removed as soon as it is writable. The rest are for a program that
# holds an item briefly.
_RETRY_DELAYS = (0, 0.1, 0.2, 0.3, 0.4)


class RemoveError(Exception):
    def __init__(self, path, reason):
        super().__init__(f"cannot remove {path}: {reason}")
        self.path = path
        self.reason = reason


def remove_tree(path):
    """Remove a directory tree, including read-only items in it.

    Windows refuses to remove a read-only directory, and OneDrive marks
    directories read-only as it syncs them.
    """
    try:
        shutil.rmtree(path, onexc=_make_writable_and_retry)
    except OSError as e:
        raise RemoveError(str(e.filename or path), e.strerror or str(e)) from e


def remove_tree_or_exit(path, stage):
    """Remove a tree; if it is blocked, say what to do on stderr and exit(1)."""
    try:
        remove_tree(path)
    except RemoveError as e:
        print(f"{stage}: error: {e}", file=sys.stderr)
        print("Close any program that is using it, then try again.", file=sys.stderr)
        print(f"If that does not help, delete the {OUTPUT_DIR} directory.", file=sys.stderr)
        sys.exit(1)


def _make_writable_and_retry(remove, path, error):
    if not isinstance(error, PermissionError) or remove not in (os.rmdir, os.unlink):
        raise error
    for delay in _RETRY_DELAYS:
        if delay:
            time.sleep(delay)
        try:
            # Every time, because OneDrive can mark the item again.
            _make_writable(path)
            remove(path)
            return
        except FileNotFoundError:
            return
        except PermissionError as e:
            error = e
    raise error


def _make_writable(path):
    mode = os.lstat(path).st_mode
    if not stat.S_ISLNK(mode):  # chmod would change the link's target
        os.chmod(path, stat.S_IMODE(mode) | stat.S_IWUSR)
