"""Isolate every file-based test from the owner's workspace."""

from hashlib import sha256
from pathlib import Path
from shutil import copytree

import pytest

from career_assistant import documents, storage
from scripts.generate_demo_data import generate


@pytest.fixture(scope="session")
def demo_tree(tmp_path_factory):
    root = tmp_path_factory.mktemp("synthetic")
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(root)
        generate()
    return root / "input"


@pytest.fixture
def workspace(tmp_path, monkeypatch, demo_tree):
    monkeypatch.chdir(tmp_path)
    copytree(demo_tree, tmp_path / "input")
    return tmp_path


@pytest.fixture
def sources(workspace):
    folder = workspace / "input/demo/default"
    return documents.Sources(folder / "resume.docx", folder / "job.txt", folder / "confirmed.json")


@pytest.fixture
def snapshot(sources):
    return documents.load_snapshot(sources, sources.resume.read_bytes())


@pytest.fixture
def db(workspace):
    connection = storage.connect()
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def input_hashes(workspace):
    def hashes():
        return {p: sha256(p.read_bytes()).hexdigest() for p in Path("input").rglob("*") if p.is_file()}
    return hashes


@pytest.fixture
def run_cli(sources, monkeypatch):
    from career_assistant.cli import main

    def run(*answers, scenario="default"):
        folder = sources.resume.parent.parent / scenario
        replies = iter(answers)

        def answer(prompt):
            print(prompt, end="")
            try:
                return next(replies)
            except StopIteration:
                raise EOFError from None

        monkeypatch.setattr("builtins.input", answer)
        return main([
            "run", "--resume", str(folder / "resume.docx"), "--jd", str(folder / "job.txt"),
            "--facts", str(folder / "confirmed.json"), "--mode", "mock",
        ])
    return run
