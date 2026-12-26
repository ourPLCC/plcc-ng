"""Shared test fixtures. Kept outside the plcc package so it does not ship."""

import errno
import os
import stat
import time

import pytest


class Refusals:
    """Make chosen files and directories refuse to be removed, as Windows can.

    By default a refusal lasts until the item is made writable, which is how
    Windows treats a read-only directory.
    """

    def __init__(self, monkeypatch):
        self._refused = {}
        self.attempts = 0
        self.sleeps = []
        self._real_chmod = os.chmod
        monkeypatch.setattr(os, 'rmdir', self._guard(os.rmdir))
        monkeypatch.setattr(os, 'unlink', self._guard(os.unlink))
        monkeypatch.setattr(os, 'chmod', self._chmod)
        monkeypatch.setattr(time, 'sleep', self.sleeps.append)

    def add(self, path, times=None, clears=True, error=errno.EACCES):
        """Refuse `path` until made writable, or for `times` attempts.

        With clears=False and no `times`, refuse it for good.
        """
        self._refused[self._key(path)] = [times, clears and times is None, error]

    @staticmethod
    def _key(path, dir_fd=None):
        info = os.stat(path, dir_fd=dir_fd, follow_symlinks=False)
        return info.st_dev, info.st_ino

    def _guard(self, real):
        def remove(path, *, dir_fd=None):
            refusal = self._refused.get(self._key(path, dir_fd))
            if refusal is not None:
                self.attempts += 1
                if refusal[0] is None or refusal[0] > 0:
                    if refusal[0] is not None:
                        refusal[0] -= 1
                    raise OSError(refusal[2], 'Access is denied', str(path))
            return real(path, dir_fd=dir_fd)
        return remove

    def _chmod(self, path, mode, **kwargs):
        self._real_chmod(path, mode, **kwargs)
        key = self._key(path)
        if mode & stat.S_IWUSR and key in self._refused and self._refused[key][1]:
            del self._refused[key]


@pytest.fixture
def refusals(monkeypatch):
    return Refusals(monkeypatch)
