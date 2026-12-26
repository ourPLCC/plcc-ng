import errno
import os
import stat

import pytest

from .remove import RemoveError, remove_tree, remove_tree_or_exit


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / 'runtime'
    (root / '__pycache__').mkdir(parents=True)
    (root / '__pycache__' / 'base.pyc').write_text('')
    (root / 'base.py').write_text('')
    return root


def test_removes_an_ordinary_tree(tree):
    remove_tree(tree)
    assert not tree.exists()


def test_removes_directories_refused_until_writable(tree, refusals):
    refusals.add(tree / '__pycache__')
    refusals.add(tree)
    remove_tree(tree)
    assert not tree.exists()


def test_removes_a_file_refused_until_writable(tree, refusals):
    refusals.add(tree / 'base.py')
    remove_tree(tree)
    assert not tree.exists()


def test_read_only_refusal_costs_no_pause(tree, refusals):
    refusals.add(tree / '__pycache__')
    remove_tree(tree)
    assert sum(refusals.sleeps) == 0


def test_waits_out_a_brief_refusal(tree, refusals):
    refusals.add(tree / '__pycache__', times=3)
    remove_tree(tree)
    assert not tree.exists()
    assert sum(refusals.sleeps) > 0


def test_lasting_refusal_raises_with_path_and_reason(tree, refusals):
    blocked = tree / '__pycache__'
    refusals.add(blocked, clears=False)
    with pytest.raises(RemoveError) as exc:
        remove_tree(tree)
    assert exc.value.path == str(blocked)
    assert exc.value.reason == 'Access is denied'


def test_lasting_refusal_is_retried_five_times_over_about_a_second(tree, refusals):
    refusals.add(tree / '__pycache__', clears=False)
    with pytest.raises(RemoveError):
        remove_tree(tree)
    assert refusals.attempts == 1 + 5
    assert sum(refusals.sleeps) == pytest.approx(1.0)


def test_other_errors_raise_without_a_retry(tree, refusals):
    refusals.add(tree / '__pycache__', clears=False, error=errno.EIO)
    with pytest.raises(RemoveError):
        remove_tree(tree)
    assert refusals.attempts == 1


def test_keeps_the_other_permissions_of_a_refused_directory(tree, refusals):
    blocked = tree / '__pycache__'
    (blocked / 'base.pyc').unlink()
    blocked.chmod(0o555)
    refusals.add(blocked, clears=False)
    with pytest.raises(RemoveError):
        remove_tree(tree)
    assert stat.S_IMODE(blocked.stat().st_mode) == 0o755


def test_leaves_the_target_of_a_refused_link_alone(tree, tmp_path, refusals):
    target = tmp_path / 'target'
    target.write_text('')
    target.chmod(0o444)
    link = tree / 'link'
    link.symlink_to(target)
    refusals.add(link, times=1)
    remove_tree(tree)
    assert not tree.exists()
    assert stat.S_IMODE(target.stat().st_mode) == 0o444


def test_item_that_disappears_during_a_retry_counts_as_removed(tree, refusals, monkeypatch):
    blocked = tree / '__pycache__'
    refusals.add(blocked, times=1)
    guarded_chmod = os.chmod

    def chmod_then_vanish(path, mode, **kwargs):
        guarded_chmod(path, mode, **kwargs)
        os.rename(path, tree.parent / 'elsewhere')

    monkeypatch.setattr(os, 'chmod', chmod_then_vanish)
    remove_tree(tree)
    assert not tree.exists()


def test_or_exit_reports_the_blocked_path_and_what_to_do(tree, refusals, capsys):
    blocked = tree / '__pycache__'
    refusals.add(blocked, clears=False)
    with pytest.raises(SystemExit) as exc:
        remove_tree_or_exit(tree, stage='plcc-python-emit')
    assert exc.value.code == 1
    assert capsys.readouterr().err == (
        f'plcc-python-emit: error: cannot remove {blocked}: Access is denied\n'
        'Close any program that is using it, then try again.\n'
        'If that does not help, delete the plcc-ng directory.\n'
    )


def test_or_exit_removes_the_tree(tree, refusals):
    refusals.add(tree)
    remove_tree_or_exit(tree, stage='plcc-make')
    assert not tree.exists()
