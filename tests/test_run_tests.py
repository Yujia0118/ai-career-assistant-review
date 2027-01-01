"""Exercise the runner without recursively invoking the whole suite."""

import subprocess
import sys
from pathlib import Path

import pytest

from scripts import run_tests


@pytest.mark.parametrize("code", [0, 1, 2, 3, 4, 5])
def test_interpreter_isolation_cleanup_and_exit_codes(tmp_path, monkeypatch, code):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(run_tests.tempfile, "tempdir", str(tmp_path))
    existing = tmp_path / "career-tests-existing"
    existing.mkdir()
    sentinel = existing / "keep.txt"
    sentinel.write_bytes(b"preserve")
    workspaces = []

    def simulate(command, *, cwd, env):
        assert cwd == Path(__file__).resolve().parents[1]
        assert command[:6] == [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
        assert command[-1] == "tests"
        assert env["PYTHONDONTWRITEBYTECODE"] == "1"
        base = Path(command[6].removeprefix("--basetemp="))
        assert base.parent.parent == tmp_path and base.parent.is_dir()
        assert base.parent != existing and not base.exists()
        base.mkdir()
        (base / "created-by-test").write_bytes(b"temporary")
        workspaces.append(base.parent)
        return subprocess.CompletedProcess(command, code)

    monkeypatch.setattr(run_tests.subprocess, "run", simulate)
    assert run_tests.main() == code
    assert run_tests.main() == code
    assert len(set(workspaces)) == 2
    assert all(not folder.exists() for folder in workspaces)
    assert sentinel.read_bytes() == b"preserve"
    assert Path.cwd() == tmp_path


def test_startup_failure_still_cleans_workspace(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_tests.tempfile, "tempdir", str(tmp_path))

    def unavailable(*args, **kwargs):
        raise OSError("interpreter unavailable")

    monkeypatch.setattr(run_tests.subprocess, "run", unavailable)
    assert run_tests.main() == 1
    assert "Cannot start pytest" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_temp_directory_creation_failure(monkeypatch, capsys):
    def blocked(**kwargs):
        raise PermissionError("access denied")

    monkeypatch.setattr(run_tests.tempfile, "mkdtemp", blocked)
    assert run_tests.main() == 1
    assert "Cannot create" in capsys.readouterr().err


def test_locked_file_warns_and_preserves_result(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_tests.tempfile, "tempdir", str(tmp_path))

    def locked(path):
        assert path.parent == tmp_path
        raise PermissionError("file locked")

    monkeypatch.setattr(run_tests.shutil, "rmtree", locked)
    monkeypatch.setattr(run_tests.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 5))
    assert run_tests.main() == 5
    assert "file locked" in capsys.readouterr().err
